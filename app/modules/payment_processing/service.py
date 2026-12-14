import json
import threading
import time
import uuid
from contextlib import nullcontext
from decimal import Decimal
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Account, OutboxEvent, Payment, PaymentStatusHistory, Wallet
from app.modules.accounts_wallet.service import (
    AccountsWalletService,
    InsufficientFundsError,
    WalletNotFoundError,
)
from app.modules.fees_commissions.service import FeeService
from app.modules.fraud_checks.service import FraudService, FraudValidationError
from app.modules.payment_processing.state_machine import (
    PaymentStateMachine,
    PaymentStatus,
)

# Used ONLY for SQLite StaticPool in-memory unit tests (SQL Server uses WITH (UPDLOCK, ROWLOCK))
_SQLITE_ONLY_LOCK = threading.Lock()


class PaymentOrchestrator:
    def __init__(self, db: Session):
        self.db = db
        self.wallet_service = AccountsWalletService(db)
        self.fee_service = FeeService(db)
        self.fraud_service = FraudService(db)

    def _record_transition(
        self,
        payment: Payment,
        sm: PaymentStateMachine,
        target: PaymentStatus,
        trigger: str,
        reason: str,
    ) -> None:
        old_status = sm.current_status.value
        sm.transition_to(target)
        payment.status = target.value
        self.db.add(
            PaymentStatusHistory(
                payment_id=payment.id,
                from_status=old_status,
                to_status=target.value,
                trigger_event=trigger,
                reason=reason,
            )
        )
        self.db.flush()

    def _await_settled_idempotent_payment(self, idempotency_key: str) -> Optional[Payment]:
        for _ in range(25):
            self.db.expire_all()
            existing = (
                self.db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()
            )
            if existing and existing.status not in ("INITIATED", "FUNDS_HELD", "SENT_TO_BILLER"):
                return existing
            time.sleep(0.02)
        return self.db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()

    def process_payment(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ) -> Payment:
        dialect_name = self.db.bind.dialect.name if self.db.bind else ""
        ctx = _SQLITE_ONLY_LOCK if dialect_name == "sqlite" else nullcontext()
        with ctx:
            return self._process_payment_tx(
                customer_id=customer_id,
                biller_service_id=biller_service_id,
                bill_reference=bill_reference,
                bill_amount=bill_amount,
                idempotency_key=idempotency_key,
                agent_id=agent_id,
            )

    def _process_payment_tx(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ) -> Payment:
        # Step 1: Acquire UPDLOCK on Wallet FIRST before any shared read on Wallet/Payment
        # to eliminate SQL Server S->U conversion deadlocks (Error 1205).
        try:
            wallet = self.wallet_service._lock_wallet_by_account(customer_id)
        except WalletNotFoundError as exc:
            raise ValueError(str(exc))

        wallet_id = wallet.id
        account = self.db.query(Account).filter(Account.id == customer_id).first()
        if not account:
            raise ValueError(f"Customer account not found for {customer_id}")

        # Step 2: Idempotency check under the wallet lock
        existing = self.db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()
        if existing:
            return self._await_settled_idempotent_payment(idempotency_key) or existing

        fee_amount, total_amount, commission = self.fee_service.compute_fee_and_total(
            biller_service_id=biller_service_id,
            amount=bill_amount,
            is_agent=agent_id is not None,
        )

        # Step 3: Insert Payment inside the active DB transaction, handling concurrent IntegrityError
        payment = Payment(
            idempotency_key=idempotency_key,
            customer_id=customer_id,
            agent_id=agent_id,
            biller_service_id=biller_service_id,
            bill_reference=bill_reference,
            bill_amount=bill_amount,
            fee_amount=fee_amount,
            agent_commission=commission,
            total_amount=total_amount,
            status=PaymentStatus.INITIATED.value,
        )
        try:
            self.db.add(payment)
            self.db.flush()
        except IntegrityError:
            self.db.rollback()
            settled = self._await_settled_idempotent_payment(idempotency_key)
            if settled:
                return settled
            raise

        sm = PaymentStateMachine(PaymentStatus.INITIATED)

        try:
            self.fraud_service.validate_payment(
                account=account, amount=bill_amount, current_payment_id=payment.id
            )
            self.wallet_service.hold_funds(
                wallet_id=wallet_id, payment_id=payment.id, amount=total_amount, commit=False
            )
            self._record_transition(
                payment, sm, PaymentStatus.FUNDS_HELD, "HOLD_FUNDS", "Fraud passed and funds held"
            )
        except (FraudValidationError, InsufficientFundsError) as exc:
            self._record_transition(
                payment, sm, PaymentStatus.REJECTED, "VALIDATION_FAILED", str(exc)
            )
            self.db.add(OutboxEvent(
                aggregate_id=payment.id,
                event_type="payment.failed",
                payload_json=json.dumps({"payment_id": payment.id, "status": payment.status, "message": str(exc)}),
            ))
            self.db.commit()
            self.db.refresh(payment)
            return payment

        # Step 4: Dispatch to biller & finalize within the locked DB transaction
        self._record_transition(
            payment, sm, PaymentStatus.SENT_TO_BILLER, "DISPATCH_BILLER", "Sent to biller"
        )
        payment.biller_transaction_id = f"EXT-{uuid.uuid4().hex[:8].upper()}"
        self._record_transition(
            payment, sm, PaymentStatus.COMPLETED, "BILLER_CONFIRMED", "Biller confirmed payment"
        )
        self.wallet_service.capture_hold(
            wallet_id=wallet_id,
            payment_id=payment.id,
            transaction_reference=f"PAY-{payment.id[:12]}",
            commit=False,
        )
        account.daily_spent_amount += bill_amount

        if agent_id and commission > Decimal("0.00"):
            agent_wallet = self.db.query(Wallet).filter(Wallet.account_id == agent_id).first()
            if agent_wallet:
                self.wallet_service.credit_agent_commission(
                    wallet_id=agent_wallet.id,
                    payment_id=payment.id,
                    commission_amount=commission,
                    transaction_reference=f"COM-{payment.id[:12]}",
                    commit=False,
                )

        # Commit payment state and its event together to avoid losing notifications after success.
        self.db.add(OutboxEvent(
            aggregate_id=payment.id,
            event_type="payment.completed",
            payload_json=json.dumps({"payment_id": payment.id, "status": payment.status}),
        ))
        self.db.commit()
        self.db.refresh(payment)
        return payment
