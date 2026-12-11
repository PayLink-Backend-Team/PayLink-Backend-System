import inspect
import json
import logging

from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db

from app.models import (
    Account,
    Biller,
    BillerCallback,
    BillerService,
    Notification,
    OutboxEvent,
    Payment,
    PaymentStatusHistory,
    Wallet,
)

from app.modules.accounts_wallet.service import AccountsWalletService

from app.modules.payment_processing.state_machine import (
    PaymentStateMachine,
    PaymentStatus,
)

from app.modules.biller_integration.schemas import (
    PaymentSubmission,
    PaymentSubmissionResult,
    BillInquiryRequest,
    BillInquiryResult,
    TopUpNetCallback,
)

from app.modules.biller_integration.adapters import (
    BaseBillInquiryAdapter,
    ElectroCoAdapter,
    AquaCoAdapter,
    TopUpNetAdapter,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1/biller-integration",
    tags=["Biller Integration"],
)


# ==================================================
# Adapter Factory
# ==================================================

ADAPTERS = {
    "electroco": ElectroCoAdapter,
    "aquaco": AquaCoAdapter,
    "topupnet": TopUpNetAdapter,
}


def get_adapter(biller_code: str):

    adapter_class = ADAPTERS.get(biller_code.lower())

    if adapter_class is None:
        raise HTTPException(
            status_code=404,
            detail=f"Unsupported biller: {biller_code}",
        )

    return adapter_class()


# ==================================================
# Outbox Helper
# ==================================================

def create_outbox_event(
    db: Session,
    event_type: str,
    routing_key: str,
    payload: dict,
):
    """
    Store an event in the Outbox table.

    The event will be published by outbox_publisher.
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

    db.add(event)

    return event


# ==================================================
# Notification Helper
# ==================================================

def create_payment_notification(
    db: Session,
    payment: Payment,
    account: Account,
    template_code: str,
    message: str,
):
    """
    Create a persistent notification and its Outbox event.
    """

    if not account.phone_number:

        logger.warning(
            "Notification skipped: customer has no phone number. "
            "Payment=%s",
            payment.id,
        )

        return

    notification = Notification(
        payment_id=payment.id,
        recipient_phone=account.phone_number,
        channel="SMS",
        template_code=template_code,
        message_body=message,
        status="PENDING",
        retry_count=0,
    )

    db.add(notification)

    # Generate notification ID before creating its event.
    db.flush()

    create_outbox_event(
        db=db,
        event_type="NotificationRequested",
        routing_key="notification.requested",
        payload={
            "payment_id": payment.id,
            "notification": {
                "notification_id": notification.id,
                "channel": "sms",
                "recipient": notification.recipient_phone,
                "message": notification.message_body,
            },
        },
    )


# ==================================================
# Payment Event Helper
# ==================================================

def create_payment_event(
    db: Session,
    payment: Payment,
    event_type: str,
    routing_key: str,
    message: str,
):
    create_outbox_event(
        db=db,
        event_type=event_type,
        routing_key=routing_key,
        payload={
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
        },
    )


# ==================================================
# Direct Payment Submission
# ==================================================

@router.post(
    "/{biller_code}/payments",
    response_model=PaymentSubmissionResult,
)
async def submit_payment(
    biller_code: str,
    request: PaymentSubmission,
):

    adapter = get_adapter(biller_code)

    try:

        result = adapter.submit_payment(request)

        if inspect.isawaitable(result):
            result = await result

        return result

    except HTTPException:
        raise

    except Exception as exc:

        logger.exception(
            "Biller payment request failed: %s",
            biller_code,
        )

        raise HTTPException(
            status_code=502,
            detail="Biller payment request failed",
        ) from exc


# ==================================================
# Bill Inquiry
# ==================================================

@router.post(
    "/{biller_code}/inquiry",
    response_model=BillInquiryResult,
)
async def inquire_bill(
    biller_code: str,
    request: BillInquiryRequest,
):

    adapter = get_adapter(biller_code)

    if not isinstance(adapter, BaseBillInquiryAdapter):

        raise HTTPException(
            status_code=501,
            detail=f"{biller_code} does not support bill inquiry",
        )

    try:

        result = adapter.inquire_bill(request)

        if inspect.isawaitable(result):
            result = await result

        return result

    except HTTPException:
        raise

    except Exception as exc:

        logger.exception(
            "Bill inquiry failed: %s",
            biller_code,
        )

        raise HTTPException(
            status_code=502,
            detail="Bill inquiry failed",
        ) from exc


# ==================================================
# TopUpNet Callback
# ==================================================

@router.post("/topupnet/callback")
def receive_topupnet_callback(
    payload: TopUpNetCallback,
    db: Session = Depends(get_db),
):

    try:

        # ------------------------------------------
        # Step 1: Check Duplicate Callback
        # ------------------------------------------

        existing_callback = (
            db.query(BillerCallback)
            .filter(
                BillerCallback.callback_reference
                == payload.callback_reference
            )
            .first()
        )

        if existing_callback:

            logger.warning(
                "Duplicate TopUpNet callback ignored: %s",
                payload.callback_reference,
            )

            return {
                "status": "duplicate_ignored",
                "callback_reference": payload.callback_reference,
            }

        # ------------------------------------------
        # Step 2: Find Original Payment
        # ------------------------------------------

        payment = (
            db.query(Payment)
            .filter(
                Payment.id == payload.payment_reference
            )
            .first()
        )

        if not payment:

            raise HTTPException(
                status_code=404,
                detail="Payment not found",
            )

        # ------------------------------------------
        # Step 3: Verify Biller
        # ------------------------------------------

        biller_service = (
            db.query(BillerService)
            .filter(
                BillerService.id == payment.biller_service_id
            )
            .first()
        )

        if not biller_service:

            raise HTTPException(
                status_code=404,
                detail="Biller service not found",
            )

        biller = (
            db.query(Biller)
            .filter(
                Biller.id == biller_service.biller_id
            )
            .first()
        )

        if not biller or biller.code.lower() != "topupnet":

            raise HTTPException(
                status_code=400,
                detail="Payment does not belong to TopUpNet",
            )

        # ------------------------------------------
        # Step 4: Verify Payment Amount
        # ------------------------------------------

        if payload.amount != payment.bill_amount:

            logger.error(
                "TopUpNet callback amount mismatch. "
                "Payment=%s Expected=%s Received=%s",
                payment.id,
                payment.bill_amount,
                payload.amount,
            )

            raise HTTPException(
                status_code=400,
                detail="Callback amount does not match payment amount",
            )

        # ------------------------------------------
        # Step 5: Load Customer Wallet
        # ------------------------------------------

        wallet = (
            db.query(Wallet)
            .filter(
                Wallet.account_id == payment.customer_id
            )
            .first()
        )

        if not wallet:

            raise HTTPException(
                status_code=404,
                detail="Customer wallet not found",
            )

        if payload.currency != wallet.currency:

            raise HTTPException(
                status_code=400,
                detail="Callback currency does not match wallet currency",
            )

        account = (
            db.query(Account)
            .filter(
                Account.id == payment.customer_id
            )
            .first()
        )

        if not account:

            raise HTTPException(
                status_code=404,
                detail="Customer account not found",
            )

        # ------------------------------------------
        # Step 6: Save Callback
        # ------------------------------------------

        callback = BillerCallback(
            biller_id=biller.id,
            callback_reference=payload.callback_reference,
            payload_json=json.dumps(
                payload.model_dump(mode="json"),
                sort_keys=True,
            ),
            status="RECEIVED",
        )

        db.add(callback)

        try:

            db.flush()

        except IntegrityError:

            db.rollback()

            logger.warning(
                "Concurrent duplicate callback ignored: %s",
                payload.callback_reference,
            )

            return {
                "status": "duplicate_ignored",
                "callback_reference": payload.callback_reference,
            }

        # ------------------------------------------
        # Step 7: Check Payment State
        # ------------------------------------------

        if payment.status not in (
            PaymentStatus.SENT_TO_BILLER.value,
            PaymentStatus.UNKNOWN.value,
        ):

            callback.status = "IGNORED"

            logger.warning(
                "Callback ignored for payment %s in state %s",
                payment.id,
                payment.status,
            )

            db.commit()

            return {
                "status": "ignored",
                "payment_status": payment.status,
            }

        # ------------------------------------------
        # Step 8: Map Provider Result
        # ------------------------------------------

        target_status = (
            PaymentStatus.COMPLETED
            if payload.status == "success"
            else PaymentStatus.FAILED
        )

        old_status = payment.status

        state_machine = PaymentStateMachine(
            PaymentStatus(payment.status)
        )

        state_machine.transition_to(
            target_status
        )

        # ------------------------------------------
        # Step 9: Update Biller Reference
        # ------------------------------------------

        if payload.provider_reference:

            payment.biller_transaction_id = (
                payload.provider_reference
            )

        # ------------------------------------------
        # Step 10: Settle or Release Wallet Hold
        # ------------------------------------------

        wallet_service = AccountsWalletService(db)

        if target_status == PaymentStatus.COMPLETED:

            wallet_service.capture_hold(
                wallet_id=wallet.id,
                payment_id=payment.id,
                transaction_reference=f"PAY-{payment.id[:12]}",
                commit=False,
            )

            account.daily_spent_amount += (
                payment.bill_amount
            )

            # Credit agent commission.
            if (
                payment.agent_id
                and payment.agent_commission > Decimal("0.00")
            ):

                agent_wallet = (
                    db.query(Wallet)
                    .filter(
                        Wallet.account_id == payment.agent_id
                    )
                    .first()
                )

                if agent_wallet:

                    wallet_service.credit_agent_commission(
                        wallet_id=agent_wallet.id,
                        payment_id=payment.id,
                        commission_amount=payment.agent_commission,
                        transaction_reference=f"COM-{payment.id[:12]}",
                        commit=False,
                    )

        else:

            wallet_service.release_hold(
                wallet_id=wallet.id,
                payment_id=payment.id,
                commit=False,
            )

        # ------------------------------------------
        # Step 11: Update Payment Status
        # ------------------------------------------

        payment.status = target_status.value

        db.add(
            PaymentStatusHistory(
                payment_id=payment.id,
                from_status=old_status,
                to_status=target_status.value,
                trigger_event="TOPUPNET_CALLBACK",
                reason=(
                    payload.message
                    or "TopUpNet callback received"
                ),
            )
        )

        callback.status = target_status.value

        # ------------------------------------------
        # Step 12: Create Payment Outbox Event
        # ------------------------------------------

        if target_status == PaymentStatus.COMPLETED:

            event_type = "PaymentCompleted"
            routing_key = "payment.completed"

            notification_message = (
                f"Your payment {payment.id} "
                "has been completed successfully."
            )

        else:

            event_type = "PaymentFailed"
            routing_key = "payment.failed"

            notification_message = (
                f"Your payment {payment.id} failed: "
                f"{payload.message or 'TopUpNet payment failed'}"
            )

        create_payment_event(
            db=db,
            payment=payment,
            event_type=event_type,
            routing_key=routing_key,
            message=notification_message,
        )

        # ------------------------------------------
        # Step 13: Create Notification and Outbox Event
        # ------------------------------------------

        create_payment_notification(
            db=db,
            payment=payment,
            account=account,
            template_code=event_type.upper(),
            message=notification_message,
        )

        # ------------------------------------------
        # Step 14: Commit Everything Together
        # ------------------------------------------

        db.commit()

        db.refresh(payment)

        logger.info(
            "TopUpNet callback processed successfully. "
            "Payment=%s Status=%s",
            payment.id,
            payment.status,
        )

        return {
            "status": "processed",
            "payment_reference": payment.id,
            "payment_status": payment.status,
        }

    except HTTPException:

        db.rollback()
        raise

    except Exception:

        db.rollback()

        logger.exception(
            "Failed to process TopUpNet callback"
        )

        raise HTTPException(
            status_code=500,
            detail="Failed to process TopUpNet callback",
        )