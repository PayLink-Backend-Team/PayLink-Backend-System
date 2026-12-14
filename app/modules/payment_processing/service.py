import asyncio
import logging
import time
from decimal import Decimal
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import Account, Biller, BillerService, Payment
from app.modules.accounts_wallet.service import (
    AccountsWalletService,
    InsufficientFundsError,
    WalletNotFoundError,
)
from app.modules.biller_integration.factory import BillerAdapterFactory, UnsupportedBillerError
from app.modules.biller_integration.interfaces import (
    BillerAdapter,
    BillerPaymentResult,
    BillerPaymentStatus,
)
from app.modules.fees_commissions.service import FeeService
from app.modules.fraud_checks.service import FraudService, FraudValidationError
from app.modules.payment_processing.locking import transaction_guard
from app.modules.payment_processing.settlement import (
    PaymentSettlement,
    record_event,
    record_transition,
)
from app.modules.payment_processing.state_machine import PaymentStatus

logger = logging.getLogger(__name__)

_IN_FLIGHT = ("INITIATED", "FUNDS_HELD", "SENT_TO_BILLER")


class PaymentOrchestrator:
    """Runs a payment in two short transactions with the biller call between them.

    1. Lock the wallet, validate, hold the funds, mark SENT_TO_BILLER, commit.
    2. Call the biller with no database lock held.
    3. Settle the outcome in a second transaction.
    """

    def __init__(self, db: Session):
        self.db = db
        self.wallet_service = AccountsWalletService(db)
        self.fee_service = FeeService(db)
        self.fraud_service = FraudService(db)

    def process_payment(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ) -> Payment:
        with transaction_guard(self.db):
            payment, adapter = self._hold_and_mark_sent(
                customer_id=customer_id,
                biller_service_id=biller_service_id,
                bill_reference=bill_reference,
                bill_amount=bill_amount,
                idempotency_key=idempotency_key,
                agent_id=agent_id,
            )

        if payment is None:  # duplicate request
            return self._await_first_result(idempotency_key)
        if adapter is None:  # rejected before reaching the biller
            return payment

        payment_id = payment.id
        self.db.rollback()  # release the connection while waiting for the biller
        result = self._submit(adapter, bill_reference, bill_amount, payment_id)
        settled, _ = PaymentSettlement(self.db).apply(payment_id, result)
        return settled

    @staticmethod
    def _submit(
        adapter: BillerAdapter, bill_reference: str, amount: Decimal, payment_id: str
    ) -> BillerPaymentResult:
        try:
            return asyncio.run(
                adapter.submit_payment(
                    customer_reference=bill_reference,
                    amount=amount,
                    payment_reference=payment_id,
                )
            )
        except Exception as exc:  # unsure whether the biller was charged
            logger.exception("Biller call failed for payment %s", payment_id)
            return BillerPaymentResult(
                payment_reference=payment_id,
                status=BillerPaymentStatus.UNKNOWN,
                message=f"Biller call failed: {type(exc).__name__}",
            )

    def _await_first_result(self, idempotency_key: str) -> Payment:
        """Wait until the original request has an answer (or the biller accepted it)."""
        self.db.rollback()
        deadline = time.monotonic() + settings.BILLER_HTTP_TIMEOUT_SECONDS + 2
        while True:
            self.db.rollback()
            existing = (
                self.db.query(Payment)
                .populate_existing()
                .filter(Payment.idempotency_key == idempotency_key)
                .one()
            )
            if (
                existing.status not in _IN_FLIGHT
                or existing.biller_transaction_id
                or time.monotonic() >= deadline
            ):
                return existing
            time.sleep(0.05)

    def _hold_and_mark_sent(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str],
    ) -> tuple[Optional[Payment], Optional[BillerAdapter]]:
        # Acquire UPDLOCK on Wallet FIRST before any shared read on Wallet/Payment
        # to eliminate SQL Server S->U conversion deadlocks (Error 1205).
        try:
            wallet = self.wallet_service._lock_wallet_by_account(customer_id)
        except WalletNotFoundError as exc:
            raise ValueError(str(exc))

        account = self.db.query(Account).filter(Account.id == customer_id).first()
        if not account:
            raise ValueError(f"Customer account not found for {customer_id}")

        if self.db.query(Payment.id).filter(Payment.idempotency_key == idempotency_key).first():
            self.db.rollback()
            return None, None

        biller_code = (
            self.db.query(Biller.code)
            .join(BillerService, BillerService.biller_id == Biller.id)
            .filter(BillerService.id == biller_service_id)
            .scalar()
        )
        if biller_code is None:
            raise ValueError(f"Biller service not found: {biller_service_id}")

        fee_amount, total_amount, commission = self.fee_service.compute_fee_and_total(
            biller_service_id=biller_service_id,
            amount=bill_amount,
            is_agent=agent_id is not None,
        )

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
            return None, None

        try:
            adapter = BillerAdapterFactory.create(biller_code)
            self.fraud_service.validate_payment(
                account=account, amount=bill_amount, current_payment_id=payment.id
            )
            self.wallet_service.hold_funds(
                wallet_id=wallet.id, payment_id=payment.id, amount=total_amount, commit=False
            )
            record_transition(
                self.db,
                payment,
                PaymentStatus.FUNDS_HELD,
                "HOLD_FUNDS",
                "Fraud passed and funds held",
            )
        except (UnsupportedBillerError, FraudValidationError, InsufficientFundsError) as exc:
            record_transition(
                self.db, payment, PaymentStatus.REJECTED, "VALIDATION_FAILED", str(exc)
            )
            record_event(self.db, payment, "payment.failed", str(exc))
            self.db.commit()
            self.db.refresh(payment)
            return payment, None

        record_transition(
            self.db, payment, PaymentStatus.SENT_TO_BILLER, "DISPATCH_BILLER", "Sent to biller"
        )
        self.db.commit()
        return payment, adapter
