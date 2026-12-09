import threading
import uuid
from collections import defaultdict
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session

from app.models import Account, Payment, PaymentStatusHistory, Wallet
from app.modules.accounts_wallet.service import (
    AccountsWalletService,
    InsufficientFundsError,
)
from app.modules.fees_commissions.service import FeeService
from app.modules.fraud_checks.service import FraudService, FraudValidationError
from app.modules.payment_processing.state_machine import (
    PaymentStateMachine,
    PaymentStatus,
)

# Per-wallet lock for process-level serialization (supplements DB row locks)
_WALLET_LOCKS: dict = defaultdict(threading.Lock)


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

    def process_payment(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ) -> Payment:
        # Step 1: Idempotency check (Hard Case #1)
        existing = self.db.query(Payment).filter(Payment.idempotency_key == idempotency_key).first()
        if existing:
            return existing

        account = self.db.query(Account).filter(Account.id == customer_id).first()
        if not account or not account.wallet:
            raise ValueError(f"Customer account or wallet not found for {customer_id}")

        wallet_id = account.wallet.id
        fee_amount, total_amount, commission = self.fee_service.compute_fee_and_total(
            biller_service_id=biller_service_id,
            amount=bill_amount,
            is_agent=agent_id is not None,
        )

        with _WALLET_LOCKS[wallet_id]:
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
            self.db.add(payment)
            self.db.commit()
            self.db.refresh(payment)

            sm = PaymentStateMachine(PaymentStatus.INITIATED)

            try:
                self.fraud_service.validate_payment(
                    account=account, amount=bill_amount, current_payment_id=payment.id
                )
                self.wallet_service.hold_funds(
                    wallet_id=wallet_id, payment_id=payment.id, amount=total_amount
                )
                self._record_transition(
                    payment,
                    sm,
                    PaymentStatus.FUNDS_HELD,
                    "HOLD_FUNDS",
                    "Fraud passed and funds held",
                )
            except (FraudValidationError, InsufficientFundsError) as exc:
                self._record_transition(
                    payment, sm, PaymentStatus.REJECTED, "VALIDATION_FAILED", str(exc)
                )
                self.db.commit()
                self.db.refresh(payment)
                return payment

            # Dispatch to biller (synchronous stub; Salah plugs BillerAdapterFactory here in Stage 2)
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
            )
            account.daily_spent_amount += bill_amount

            if agent_id and commission > Decimal("0.00"):
                agent_wallet = self.db.query(Wallet).filter(Wallet.account_id == agent_id).first()
                if agent_wallet:
                    self.wallet_service.top_up(
                        wallet_id=agent_wallet.id,
                        amount=commission,
                        transaction_reference=f"COM-{payment.id[:12]}",
                        description=f"Agent commission for payment {payment.id}",
                    )

            self.db.commit()
            self.db.refresh(payment)
            return payment
