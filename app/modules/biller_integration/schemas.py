from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field, HttpUrl


# Unified payment statuses
class BillerPaymentStatus(str, Enum):
    COMPLETED = "completed"
    FAILED = "failed"
    ACCEPTED = "accepted"
    UNKNOWN = "unknown"


# Payment request sent to any Biller Adapter
class PaymentSubmission(BaseModel):
    payment_reference: str
    customer_reference: str
    amount: Decimal = Field(gt=0)
    currency: str = "EGP"
    callback_url: HttpUrl | None = None


# Unified payment response
class PaymentSubmissionResult(BaseModel):
    payment_reference: str
    status: BillerPaymentStatus
    provider_reference: str | None = None
    message: str | None = None


# Bill inquiry request
class BillInquiryRequest(BaseModel):
    customer_reference: str


# Unified bill inquiry response
class BillInquiryResult(BaseModel):
    customer_reference: str
    amount_due: Decimal
    currency: str
    status: str

from pydantic import field_validator
from typing import Literal

class TopUpNetCallback(BaseModel):
    callback_reference: str = Field(min_length=1, max_length=128)
    payment_reference: str
    status: Literal["success", "failed"]
    provider_reference: str | None = Field(default=None, max_length=100)
    message: str | None = None

    @field_validator("status", mode="before")
    @classmethod
    def normalize_status(cls, value):
        value = str(value).strip().lower()

        if value in ("success", "completed"):
            return "success"

        if value == "failed":
            return "failed"

        raise ValueError("Callback status must be success or failed")