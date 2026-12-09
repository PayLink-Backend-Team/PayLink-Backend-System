from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class FeePreviewRequest(BaseModel):
    biller_service_id: str
    amount: Decimal = Field(..., gt=0)
    is_agent: bool = False


class FeePreviewResponse(BaseModel):
    biller_service_id: str
    bill_amount: Decimal
    fee_amount: Decimal
    agent_commission: Decimal
    total_amount: Decimal


class CreatePaymentRequest(BaseModel):
    customer_id: str
    biller_service_id: str
    bill_reference: str
    bill_amount: Decimal = Field(..., gt=0)
    agent_id: Optional[str] = None


class PaymentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    idempotency_key: str
    customer_id: str
    agent_id: Optional[str]
    biller_service_id: str
    bill_reference: str
    biller_transaction_id: Optional[str]
    bill_amount: Decimal
    fee_amount: Decimal
    agent_commission: Decimal
    total_amount: Decimal
    status: str
    retry_count: int
    created_at: datetime
    updated_at: datetime
