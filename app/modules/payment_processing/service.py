import json
import logging
import os
import threading

from contextlib import nullcontext
from decimal import Decimal
from typing import Optional

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    Account,
    Biller,
    BillerService,
    Notification,
    OutboxEvent,
    Payment,
    PaymentStatusHistory,
    Wallet,
)

from app.modules.accounts_wallet.service import (
    AccountsWalletService,
    InsufficientFundsError,
    WalletNotFoundError,
)

from app.modules.fees_commissions.service import FeeService

from app.modules.fraud_checks.service import (
    FraudService,
    FraudValidationError,
)

from app.modules.payment_processing.state_machine import (
    PaymentStateMachine,
    PaymentStatus,
)

from app.modules.biller_integration.adapters import (
    ElectroCoAdapter,
    AquaCoAdapter,
    TopUpNetAdapter,
)

from app.modules.biller_integration.schemas import (
    PaymentSubmission,
    PaymentSubmissionResult,
    BillerPaymentStatus,
)


logger = logging.getLogger(__name__)


# Used ONLY for SQLite in-memory unit tests.
_SQLITE_ONLY_LOCK = threading.Lock()


class PaymentOrchestrator:

    def __init__(self, db: Session):
        self.db = db
        self.wallet_service = AccountsWalletService(db)
        self.fee_service = FeeService(db)
        self.fraud_service = FraudService(db)

    # ==================================================
    # OUTBOX EVENT HELPERS
    # ==================================================

    def _add_outbox_event(
        self,
        event_type: str,
        routing_key: str,
        payload: dict,
    ) -> None:
        """
        Insert an event into SQL Server.

        The event is committed together with the
        associated business transaction.
        """

        event = OutboxEvent(
            event_type=event_type,
            routing_key=routing_key,
            payload_json=json.dumps(
                payload,
                ensure_ascii=False,
                default=str,
            ),
            status="PENDING",
            attempts=0,
        )

        self.db.add(event)

        logger.info(
            "Outbox event created: type=%s routing_key=%s",
            event_type,
            routing_key,
        )

    def _add_payment_event(
        self,
        payment: Payment,
        event_type: str,
        routing_key: str,
        message: str,
    ) -> None:
        """
        Create an event containing the payment information.
        """

        payload = {
            "payment_id": payment.id,
            "payment_reference": payment.id,
            "customer_id": payment.customer_id,
            "agent_id": payment.agent_id,
            "biller_service_id": payment.biller_service_id,
            "bill_reference": payment.bill_reference,
            "biller_transaction_id": payment.biller_transaction_id,
            "bill_amount": str(payment.bill_amount),
            "fee_amount": str(payment.fee_amount),
            "total_amount": str(payment.total_amount),
            "status": payment.status,
            "message": message,
        }

        self._add_outbox_event(
            event_type=event_type,
            routing_key=routing_key,
            payload=payload,
        )

    def _add_notification_event(
        self,
        payment: Payment,
        account: Account,
        template_code: str,
        message: str,
    ) -> None:
        """
        Create a persistent notification record
        and an Outbox event requesting delivery.
        """

        if not account.phone_number:
            logger.warning(
                "Notification skipped: customer has no phone number. "
                "Payment=%s",
                payment.id,
            )
            return

        # Create the notification database record.
        notification = Notification(
            payment_id=payment.id,
            recipient_phone=account.phone_number,
            channel="SMS",
            template_code=template_code,
            message_body=message,
            status="PENDING",
            retry_count=0,
        )

        self.db.add(notification)

        # Generate the notification ID before
        # constructing the corresponding event.
        self.db.flush()

        payload = {
            "payment_id": payment.id,
            "notification": {
                "notification_id": notification.id,
                "channel": "sms",
                "recipient": notification.recipient_phone,
                "message": notification.message_body,
            },
        }

        self._add_outbox_event(
            event_type="NotificationRequested",
            routing_key="notification.requested",
            payload=payload,
        )

    def _publish_final_payment_events(
        self,
        payment: Payment,
        account: Account,
        event_type: str,
        routing_key: str,
        notification_message: str,
    ) -> None:
        """
        Add payment and notification events.

        Both events are stored in the same database
        transaction as the payment status update.
        """

        self._add_payment_event(
            payment=payment,
            event_type=event_type,
            routing_key=routing_key,
            message=notification_message,
        )

        self._add_notification_event(
            payment=payment,
            account=account,
            template_code=event_type.upper(),
            message=notification_message,
        )

    # ==================================================
    # PAYMENT STATE TRANSITIONS
    # ==================================================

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

    # ==================================================
    # BILLER ADAPTER FACTORY
    # ==================================================

    def _get_adapter(self, biller_code: str):

        biller_code = biller_code.lower()

        if biller_code == "electroco":

            return ElectroCoAdapter(
                base_url=os.getenv(
                    "ELECTROCO_BASE_URL",
                    "http://127.0.0.1:8001",
                ),
                mock_scenario=os.getenv(
                    "ELECTROCO_MOCK_SCENARIO"
                ),
            )

        if biller_code == "aquaco":

            return AquaCoAdapter(
                base_url=os.getenv(
                    "AQUACO_BASE_URL",
                    "http://127.0.0.1:8002",
                ),
            )

        if biller_code == "topupnet":

            return TopUpNetAdapter(
                base_url=os.getenv(
                    "TOPUPNET_BASE_URL",
                    "http://127.0.0.1:8003",
                ),
            )

        raise ValueError(
            f"Unsupported biller: {biller_code}"
        )

    # ==================================================
    # PAYMENT PREPARATION
    # ==================================================

    def _prepare_payment(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ):

        # Step 1: Lock wallet FIRST.
        try:

            wallet = self.wallet_service._lock_wallet_by_account(
                customer_id
            )

        except WalletNotFoundError as exc:

            raise ValueError(str(exc)) from exc

        wallet_id = wallet.id

        # Step 2: Idempotency check.
        existing = (
            self.db.query(Payment)
            .filter(
                Payment.idempotency_key == idempotency_key
            )
            .first()
        )

        if existing:

            return existing, None, None

        # Step 3: Load biller service.
        biller_service = (
            self.db.query(BillerService)
            .filter(
                BillerService.id == biller_service_id
            )
            .first()
        )

        if not biller_service:

            raise ValueError(
                f"Biller service not found: {biller_service_id}"
            )

        if not biller_service.is_active:

            raise ValueError(
                "Biller service is inactive"
            )

        biller = (
            self.db.query(Biller)
            .filter(
                Biller.id == biller_service.biller_id
            )
            .first()
        )

        if not biller:

            raise ValueError("Biller not found")

        if not biller.is_active:

            raise ValueError("Biller is inactive")

        # Step 4: Select adapter.
        adapter = self._get_adapter(biller.code)

        # Step 5: Prepare callback URL for TopUpNet.
        callback_url = None

        if biller.code.lower() == "topupnet":

            callback_url = os.getenv(
                "TOPUPNET_CALLBACK_URL"
            )

            if not callback_url:

                raise ValueError(
                    "TOPUPNET_CALLBACK_URL is required"
                )

        # Step 6: Calculate fees.
        fee_amount, total_amount, commission = (
            self.fee_service.compute_fee_and_total(
                biller_service_id=biller_service_id,
                amount=bill_amount,
                is_agent=agent_id is not None,
            )
        )

        # Step 7: Load account.
        account = (
            self.db.query(Account)
            .filter(
                Account.id == customer_id
            )
            .first()
        )

        if not account:

            raise ValueError(
                f"Customer account not found: {customer_id}"
            )

        # Step 8: Create payment.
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

            existing = (
                self.db.query(Payment)
                .filter(
                    Payment.idempotency_key == idempotency_key
                )
                .first()
            )

            if existing:
                return existing, None, None

            raise

        sm = PaymentStateMachine(
            PaymentStatus.INITIATED
        )

        # Step 9: Fraud validation and funds reservation.
        try:

            self.fraud_service.validate_payment(
                account=account,
                amount=bill_amount,
                current_payment_id=payment.id,
            )

            self.wallet_service.hold_funds(
                wallet_id=wallet_id,
                payment_id=payment.id,
                amount=total_amount,
                commit=False,
            )

            self._record_transition(
                payment,
                sm,
                PaymentStatus.FUNDS_HELD,
                "HOLD_FUNDS",
                "Fraud passed and funds held",
            )

        except (
            FraudValidationError,
            InsufficientFundsError,
        ) as exc:

            self._record_transition(
                payment,
                sm,
                PaymentStatus.REJECTED,
                "VALIDATION_FAILED",
                str(exc),
            )

            # Publish rejection and notification events
            # within the same transaction.
            self._publish_final_payment_events(
                payment=payment,
                account=account,
                event_type="PaymentRejected",
                routing_key="payment.failed",
                notification_message=(
                    f"Your payment {payment.id} was rejected: {exc}"
                ),
            )

            self.db.commit()
            self.db.refresh(payment)

            return payment, None, None

        # Step 10: Mark payment as sent.
        self._record_transition(
            payment,
            sm,
            PaymentStatus.SENT_TO_BILLER,
            "DISPATCH_BILLER",
            f"Payment dispatched to {biller.code}",
        )

        # Commit before making external HTTP request.
        self.db.commit()
        self.db.refresh(payment)

        # Step 11: Build adapter request.
        submission = PaymentSubmission(
            payment_reference=payment.id,
            customer_reference=bill_reference,
            amount=bill_amount,
            currency="EGP",
            callback_url=callback_url,
        )

        return payment, adapter, submission

    # ==================================================
    # PAYMENT FINALIZATION
    # ==================================================

    def _finalize_payment(
        self,
        customer_id: str,
        payment_id: str,
        result: PaymentSubmissionResult,
        publish_unknown_event: bool = True,
    ) -> Payment:

        # Step 1: Lock wallet.
        try:

            wallet = self.wallet_service._lock_wallet_by_account(
                customer_id
            )

        except WalletNotFoundError as exc:

            raise ValueError(str(exc)) from exc

        # Step 2: Load payment.
        payment = (
            self.db.query(Payment)
            .filter(
                Payment.id == payment_id
            )
            .first()
        )

        if not payment:

            raise ValueError(
                f"Payment not found: {payment_id}"
            )

        # Another process or callback may have settled it.
        if payment.status not in (
            PaymentStatus.SENT_TO_BILLER.value,
            PaymentStatus.UNKNOWN.value,
        ):

            self.db.commit()
            self.db.refresh(payment)

            return payment

        if result.provider_reference:

            payment.biller_transaction_id = (
                result.provider_reference
            )

        current_status = PaymentStatus(
            payment.status
        )

        sm = PaymentStateMachine(
            current_status
        )

        account = (
            self.db.query(Account)
            .filter(
                Account.id == customer_id
            )
            .first()
        )

        if not account:

            raise ValueError(
                "Customer account not found"
            )

        result_status = result.status

        # --------------------------------------------------
        # COMPLETED
        # --------------------------------------------------

        if result_status == BillerPaymentStatus.COMPLETED:

            self._record_transition(
                payment,
                sm,
                PaymentStatus.COMPLETED,
                "BILLER_CONFIRMED",
                result.message or "Biller confirmed payment",
            )

            self.wallet_service.capture_hold(
                wallet_id=wallet.id,
                payment_id=payment.id,
                transaction_reference=f"PAY-{payment.id[:12]}",
                commit=False,
            )

            account.daily_spent_amount += payment.bill_amount

            # Agent commission.
            if (
                payment.agent_id
                and payment.agent_commission > Decimal("0.00")
            ):

                agent_wallet = (
                    self.db.query(Wallet)
                    .filter(
                        Wallet.account_id == payment.agent_id
                    )
                    .first()
                )

                if agent_wallet:

                    self.wallet_service.credit_agent_commission(
                        wallet_id=agent_wallet.id,
                        payment_id=payment.id,
                        commission_amount=payment.agent_commission,
                        transaction_reference=f"COM-{payment.id[:12]}",
                        commit=False,
                    )

            # Payment and notification events.
            # Both are stored in this same DB transaction.
            self._publish_final_payment_events(
                payment=payment,
                account=account,
                event_type="PaymentCompleted",
                routing_key="payment.completed",
                notification_message=(
                    f"Your payment {payment.id} has been completed successfully."
                ),
            )

        # --------------------------------------------------
        # FAILED
        # --------------------------------------------------

        elif result_status == BillerPaymentStatus.FAILED:

            self._record_transition(
                payment,
                sm,
                PaymentStatus.FAILED,
                "BILLER_REJECTED",
                result.message or "Biller rejected payment",
            )

            self.wallet_service.release_hold(
                wallet_id=wallet.id,
                payment_id=payment.id,
                commit=False,
            )

            self._publish_final_payment_events(
                payment=payment,
                account=account,
                event_type="PaymentFailed",
                routing_key="payment.failed",
                notification_message=(
                    f"Your payment {payment.id} failed: "
                    f"{result.message or 'Biller rejected payment'}"
                ),
            )

        # --------------------------------------------------
        # UNKNOWN
        # --------------------------------------------------

        elif result_status == BillerPaymentStatus.UNKNOWN:

            if current_status != PaymentStatus.UNKNOWN:

                self._record_transition(
                    payment,
                    sm,
                    PaymentStatus.UNKNOWN,
                    "BILLER_STATUS_UNKNOWN",
                    result.message or "Biller payment status is unknown",
                )

                # Publish only when entering UNKNOWN for
                # the first time. Reconciliation retries
                # must not create an endless event loop.
                if publish_unknown_event:

                    self._add_payment_event(
                        payment=payment,
                        event_type="PaymentUnknown",
                        routing_key="payment.unknown",
                        message=(
                            result.message
                            or "Biller payment status is unknown"
                        ),
                    )

            # Keep wallet funds held.
            # Reconciliation will check the provider later.

        # --------------------------------------------------
        # ACCEPTED
        # --------------------------------------------------

        elif result_status == BillerPaymentStatus.ACCEPTED:

            # TopUpNet accepted the request asynchronously.
            # Wait for callback or reconciliation.
            self.db.add(
                PaymentStatusHistory(
                    payment_id=payment.id,
                    from_status=payment.status,
                    to_status=payment.status,
                    trigger_event="BILLER_ACCEPTED",
                    reason=(
                        result.message
                        or "Biller accepted asynchronous request"
                    ),
                )
            )

            self._add_payment_event(
                payment=payment,
                event_type="PaymentAccepted",
                routing_key="payment.accepted",
                message=(
                    result.message
                    or "Biller accepted asynchronous payment"
                ),
            )

        else:

            raise ValueError(
                f"Unsupported biller result status: {result_status}"
            )

        # One commit for:
        # Payment changes + wallet ledger + history
        # + Outbox events + Notification records.
        self.db.commit()

        self.db.refresh(payment)

        return payment

    # ==================================================
    # MAIN PAYMENT FLOW
    # ==================================================

    async def process_payment(
        self,
        customer_id: str,
        biller_service_id: str,
        bill_reference: str,
        bill_amount: Decimal,
        idempotency_key: str,
        agent_id: Optional[str] = None,
    ) -> Payment:

        dialect_name = (
            self.db.bind.dialect.name
            if self.db.bind
            else ""
        )

        lock_context = (
            _SQLITE_ONLY_LOCK
            if dialect_name == "sqlite"
            else nullcontext()
        )

        # Phase 1: Prepare payment and reserve funds.
        with lock_context:

            payment, adapter, submission = (
                self._prepare_payment(
                    customer_id=customer_id,
                    biller_service_id=biller_service_id,
                    bill_reference=bill_reference,
                    bill_amount=bill_amount,
                    idempotency_key=idempotency_key,
                    agent_id=agent_id,
                )
            )

        # Existing or rejected payment.
        if adapter is None or submission is None:
            return payment

        # Phase 2: Submit payment to external Biller.
        try:

            result = await adapter.submit_payment(
                submission
            )

        except Exception as exc:

            logger.exception(
                "Unexpected Biller integration error. Payment=%s",
                payment.id,
            )

            result = PaymentSubmissionResult(
                payment_reference=payment.id,
                status=BillerPaymentStatus.UNKNOWN,
                message=(
                    f"Unexpected biller integration error: {exc}"
                ),
            )

        # Validate returned payment reference.
        if result.payment_reference != payment.id:

            result = PaymentSubmissionResult(
                payment_reference=payment.id,
                status=BillerPaymentStatus.UNKNOWN,
                message=(
                    "Biller returned a mismatched payment reference"
                ),
            )

        # Phase 3: Finalize payment and write Outbox events.
        with lock_context:

            return self._finalize_payment(
                customer_id=customer_id,
                payment_id=payment.id,
                result=result,
            )