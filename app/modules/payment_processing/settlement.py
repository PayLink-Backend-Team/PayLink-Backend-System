"""Applies a biller outcome to a payment exactly once.

Used by the request path and the TopUpNet callback, so a late or
duplicate answer can never capture or release the same hold twice.
"""

import json
from decimal import Decimal

from sqlalchemy.orm import Session

from app.models import Account, OutboxEvent, Payment, PaymentStatusHistory, Wallet
from app.modules.accounts_wallet.service import AccountsWalletService
from app.modules.biller_integration.interfaces import BillerPaymentResult, BillerPaymentStatus
from app.modules.payment_processing.locking import transaction_guard
from app.modules.payment_processing.state_machine import PaymentStateMachine, PaymentStatus

OPEN_STATUSES = (PaymentStatus.SENT_TO_BILLER.value, PaymentStatus.UNKNOWN.value)


def record_transition(
    db: Session,
    payment: Payment,
    target: PaymentStatus,
    trigger: str,
    reason: str,
) -> None:
    sm = PaymentStateMachine(PaymentStatus(payment.status))
    old_status = payment.status
    sm.transition_to(target)
    payment.status = target.value
    db.add(
        PaymentStatusHistory(
            payment_id=payment.id,
            from_status=old_status,
            to_status=target.value,
            trigger_event=trigger,
            reason=reason,
        )
    )
    db.flush()


def record_event(db: Session, payment: Payment, event_type: str, message: str = "") -> None:
    """Queue an outbox event in the same transaction as the payment outcome."""
    payload = {"payment_id": payment.id, "status": payment.status}
    if message:
        payload["message"] = message
    db.add(OutboxEvent(aggregate_id=payment.id, event_type=event_type, payload_json=json.dumps(payload)))


class PaymentSettlement:
    def __init__(self, db: Session):
        self.db = db
        self.wallet_service = AccountsWalletService(db)

    def apply(self, payment_id: str, result: BillerPaymentResult) -> tuple[Payment, bool]:
        """Return the payment and whether this call changed its status."""
        with transaction_guard(self.db):
            self.db.rollback()  # start a fresh transaction before taking the lock
            customer_id = (
                self.db.query(Payment.customer_id).filter(Payment.id == payment_id).scalar()
            )
            # Same lock order as payment creation: wallet first.
            wallet = self.wallet_service._lock_wallet_by_account(customer_id)
            payment = (
                self.db.query(Payment).populate_existing().filter(Payment.id == payment_id).one()
            )
            before = payment.status
            if before in OPEN_STATUSES:
                self._apply_locked(payment, wallet, result)
            changed = payment.status != before
            self.db.commit()
            self.db.refresh(payment)
            return payment, changed

    def _apply_locked(
        self, payment: Payment, wallet: Wallet, result: BillerPaymentResult
    ) -> None:
        if result.provider_reference:
            payment.biller_transaction_id = result.provider_reference

        if result.status == BillerPaymentStatus.CONFIRMED:
            self._complete(payment, wallet)
        elif result.status == BillerPaymentStatus.FAILED:
            self._fail_and_refund(payment, wallet, result.message or "Biller refused the payment")
        elif (
            result.status == BillerPaymentStatus.UNKNOWN
            and payment.status == PaymentStatus.SENT_TO_BILLER.value
        ):
            record_transition(
                self.db, payment, PaymentStatus.UNKNOWN, "BILLER_TIMEOUT", result.message
            )
            record_event(self.db, payment, "payment.unknown", result.message)
        # ACCEPTED: stay in SENT_TO_BILLER until the callback arrives.

    def _complete(self, payment: Payment, wallet: Wallet) -> None:
        record_transition(
            self.db, payment, PaymentStatus.COMPLETED, "BILLER_CONFIRMED", "Biller confirmed payment"
        )
        self.wallet_service.capture_hold(
            wallet_id=wallet.id,
            payment_id=payment.id,
            transaction_reference=f"PAY-{payment.id[:12]}",
            commit=False,
        )
        account = (
            self.db.query(Account)
            .populate_existing()
            .filter(Account.id == payment.customer_id)
            .one()
        )
        account.daily_spent_amount += payment.bill_amount

        if payment.agent_id and payment.agent_commission > Decimal("0.00"):
            agent_wallet = (
                self.db.query(Wallet).filter(Wallet.account_id == payment.agent_id).first()
            )
            if agent_wallet:
                self.wallet_service.credit_agent_commission(
                    wallet_id=agent_wallet.id,
                    payment_id=payment.id,
                    commission_amount=payment.agent_commission,
                    transaction_reference=f"COM-{payment.id[:12]}",
                    commit=False,
                )

        record_event(self.db, payment, "payment.completed")

    def _fail_and_refund(self, payment: Payment, wallet: Wallet, reason: str) -> None:
        record_transition(self.db, payment, PaymentStatus.FAILED, "BILLER_REFUSED", reason)
        self.wallet_service.release_hold(wallet_id=wallet.id, payment_id=payment.id, commit=False)
        record_transition(
            self.db, payment, PaymentStatus.REFUNDED, "HOLD_RELEASED", "Held funds returned"
        )
        record_event(self.db, payment, "payment.failed", reason)
