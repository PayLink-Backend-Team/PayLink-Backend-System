"""TopUpNet callback (webhook). Duplicate calls are ignored and logged."""

import json
import logging
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models import AuditLog, Biller, BillerCallback, BillerService, Payment
from app.modules.biller_integration.interfaces import BillerPaymentResult, BillerPaymentStatus
from app.modules.payment_processing.settlement import PaymentSettlement

logger = logging.getLogger(__name__)

webhooks_router = APIRouter(prefix="/webhooks", tags=["Biller Callbacks"])


class TopUpNetCallback(BaseModel):
    callback_reference: str
    payment_reference: str
    provider_reference: str
    amount: Decimal
    currency: Literal["EGP"]
    status: Literal["success", "failed"]
    message: str = ""


@webhooks_router.post("/topupnet")
def topupnet_callback(payload: TopUpNetCallback, db: Session = Depends(get_db)):
    row = (
        db.query(Payment.bill_amount, Biller.id, Biller.code)
        .join(BillerService, BillerService.id == Payment.biller_service_id)
        .join(Biller, Biller.id == BillerService.biller_id)
        .filter(Payment.id == payload.payment_reference)
        .first()
    )
    if row is None or row.code != "TOPUPNET":
        raise HTTPException(status_code=404, detail="TopUpNet payment not found")
    if row.bill_amount != payload.amount:
        raise HTTPException(status_code=409, detail="Callback amount does not match payment")

    duplicate = (
        db.query(BillerCallback.id)
        .filter(BillerCallback.callback_reference == payload.callback_reference)
        .first()
    )
    changed = False
    if duplicate is None:
        result = BillerPaymentResult(
            payment_reference=payload.payment_reference,
            provider_reference=payload.provider_reference,
            status=(
                BillerPaymentStatus.CONFIRMED
                if payload.status == "success"
                else BillerPaymentStatus.FAILED
            ),
            message=payload.message,
        )
        # Settle first: if we crash before recording, TopUpNet can safely call again.
        _, changed = PaymentSettlement(db).apply(payload.payment_reference, result)
        db.add(
            BillerCallback(
                biller_id=row.id,
                callback_reference=payload.callback_reference,
                payload_json=json.dumps(payload.model_dump(mode="json")),
                status="PROCESSED" if changed else "IGNORED",
            )
        )
        try:
            db.commit()
        except IntegrityError:
            db.rollback()

    if not changed:
        logger.warning("Ignored duplicate callback for payment %s", payload.payment_reference)
        db.add(
            AuditLog(
                action_type="CALLBACK_IGNORED",
                entity_name="PAYMENTS",
                entity_id=payload.payment_reference,
                new_values_json=json.dumps({"callback_reference": payload.callback_reference}),
            )
        )
        db.commit()
    return {"result": "processed" if changed else "ignored"}
