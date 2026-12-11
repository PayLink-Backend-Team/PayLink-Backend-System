from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import Payment

from app.modules.fees_commissions.service import FeeService

from app.modules.payment_processing.schemas import (
    CreatePaymentRequest,
    FeePreviewRequest,
    FeePreviewResponse,
    PaymentResponse,
)

from app.modules.payment_processing.service import PaymentOrchestrator


payments_router = APIRouter(
    prefix="/payments",
    tags=["Payment Processing"],
)


# --------------------------------------------------
# Fee Preview
# --------------------------------------------------

@payments_router.post(
    "/fee-preview",
    response_model=FeePreviewResponse,
)
def preview_fee(
    payload: FeePreviewRequest,
    db: Session = Depends(get_db),
):
    fee_service = FeeService(db)

    fee, total, commission = fee_service.compute_fee_and_total(
        biller_service_id=payload.biller_service_id,
        amount=payload.amount,
        is_agent=payload.is_agent,
    )

    return FeePreviewResponse(
        biller_service_id=payload.biller_service_id,
        bill_amount=payload.amount,
        fee_amount=fee,
        agent_commission=commission,
        total_amount=total,
    )


# --------------------------------------------------
# Create Payment
# --------------------------------------------------

@payments_router.post(
    "",
    response_model=PaymentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_payment(
    payload: CreatePaymentRequest,
    idempotency_key: str = Header(
        ...,
        alias="Idempotency-Key",
    ),
    db: Session = Depends(get_db),
):
    orchestrator = PaymentOrchestrator(db)

    try:
        payment = await orchestrator.process_payment(
            customer_id=payload.customer_id,
            biller_service_id=payload.biller_service_id,
            bill_reference=payload.bill_reference,
            bill_amount=payload.bill_amount,
            idempotency_key=idempotency_key,
            agent_id=payload.agent_id,
        )

        return payment

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


# --------------------------------------------------
# Get Payment
# --------------------------------------------------

@payments_router.get(
    "/{payment_id}",
    response_model=PaymentResponse,
)
def get_payment(
    payment_id: str,
    db: Session = Depends(get_db),
):
    payment = (
        db.query(Payment)
        .filter(Payment.id == payment_id)
        .first()
    )

    if not payment:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Payment not found",
        )

    return payment