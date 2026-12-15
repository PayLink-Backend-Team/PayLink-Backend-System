"""Asks the biller what happened to UNKNOWN payments (ADR-003 retry schedule).

payments.retry_count holds the number of inquiries made: the immediate one, then
retries after 1, 5 and 15 minutes. A payment is never resubmitted and never
refunded unless the biller itself reports a failure.
"""

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.models import Biller, BillerService, Payment
from app.modules.biller_integration.factory import BillerAdapterFactory
from app.modules.biller_integration.interfaces import BillerPaymentResult, BillerPaymentStatus
from app.modules.payment_processing.commands import RetryPaymentCommand
from app.modules.payment_processing.settlement import PaymentSettlement
from app.modules.payment_processing.state_machine import PaymentStatus

logger = logging.getLogger("paylink.reconciliation")

RETRY_DELAYS = (timedelta(minutes=1), timedelta(minutes=5), timedelta(minutes=15))


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class StatusInquiryService:
    def __init__(self, db: Session):
        self.db = db

    def handle_unknown_event(self, payment_id: str) -> None:
        """Immediate inquiry for a payment.unknown message. Redeliveries are ignored."""
        payment = self.db.query(Payment).populate_existing().filter(Payment.id == payment_id).first()
        if payment and payment.status == PaymentStatus.UNKNOWN.value and payment.retry_count == 0:
            self._inquire(payment_id, _utcnow())

    def run_due_retries(self, now: datetime | None = None, limit: int = 100) -> None:
        now = now or _utcnow()
        candidates = (
            self.db.query(Payment.id, Payment.retry_count, Payment.updated_at)
            .filter(
                Payment.status == PaymentStatus.UNKNOWN.value,
                Payment.retry_count.between(1, len(RETRY_DELAYS)),
            )
            .order_by(Payment.updated_at)
            .all()
        )
        due = [
            row.id
            for row in candidates
            if row.updated_at + RETRY_DELAYS[row.retry_count - 1] <= now
        ]
        for payment_id in due[:limit]:
            self._inquire(payment_id, now)

    def _inquire(self, payment_id: str, now: datetime) -> None:
        biller_code = (
            self.db.query(Biller.code)
            .join(BillerService, BillerService.biller_id == Biller.id)
            .join(Payment, Payment.biller_service_id == BillerService.id)
            .filter(Payment.id == payment_id)
            .scalar()
        )
        self.db.rollback()  # no open transaction while waiting for the biller
        try:
            adapter = BillerAdapterFactory.create(biller_code)
            result = RetryPaymentCommand(payment_id, adapter).execute()
        except Exception:
            logger.exception("Status inquiry failed for payment %s", payment_id)
            result = BillerPaymentResult(payment_id, BillerPaymentStatus.UNKNOWN)

        payment, _ = PaymentSettlement(self.db).apply(payment_id, result)
        payment.retry_count += 1
        payment.updated_at = now
        self.db.commit()
