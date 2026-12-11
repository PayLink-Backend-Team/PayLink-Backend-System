import asyncio
from decimal import Decimal
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field


app = FastAPI(
    title="ElectroCo Mock API",
    description="Mock server simulating ElectroCo electricity billing services",
    version="1.1.0",
)


# Simulated bills
BILLS = {
    "100001": {
        "amount_due": Decimal("450.00"),
        "currency": "EGP",
        "status": "UNPAID",
    },
    "100002": {
        "amount_due": Decimal("275.50"),
        "currency": "EGP",
        "status": "UNPAID",
    },
}


# In-memory payment storage.
# This is sufficient for the mock server; data is reset on restart.
PAYMENTS: dict[str, dict] = {}


class BillInquiryResponse(BaseModel):
    meter_number: str
    amount_due: Decimal
    currency: str
    status: str


class PaymentRequest(BaseModel):
    meter_number: str = Field(min_length=1)
    amount: Decimal = Field(gt=0)
    payment_reference: str = Field(min_length=1)


class PaymentResponse(BaseModel):
    meter_number: str
    payment_reference: str
    amount: Decimal
    currency: str
    status: Literal["CONFIRMED"]
    message: str
    provider_reference: str | None = None


class PaymentStatusResponse(BaseModel):
    payment_reference: str
    provider_reference: str
    status: Literal["CONFIRMED"]
    message: str


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Bill Inquiry
@app.get(
    "/api/v1/bills/{meter_number}",
    response_model=BillInquiryResponse,
)
def get_bill(meter_number: str):
    bill = BILLS.get(meter_number)

    if bill is None:
        raise HTTPException(
            status_code=404,
            detail="Bill not found",
        )

    return {
        "meter_number": meter_number,
        **bill,
    }


# Payment Status Inquiry
@app.get(
    "/api/v1/payments/{payment_reference}/status",
    response_model=PaymentStatusResponse,
)
def get_payment_status(payment_reference: str):
    payment = PAYMENTS.get(payment_reference)

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return {
        "payment_reference": payment_reference,
        "provider_reference": payment["provider_reference"],
        "status": payment["status"],
        "message": payment["message"],
    }


# Payment Submission
@app.post(
    "/api/v1/payments",
    response_model=PaymentResponse,
)
async def pay_bill(
    payment: PaymentRequest,
    mock_scenario: str | None = Header(
        default=None,
        alias="X-Mock-Scenario",
    ),
):
    if mock_scenario not in (None, "normal", "timeout"):
        raise HTTPException(
            status_code=400,
            detail="Unsupported mock scenario",
        )

    # Idempotency at the mock biller level:
    # A repeated reference must not charge the bill again.
    existing_payment = PAYMENTS.get(payment.payment_reference)

    if existing_payment:
        if (
            existing_payment["meter_number"] != payment.meter_number
            or existing_payment["amount"] != payment.amount
        ):
            raise HTTPException(
                status_code=409,
                detail="Payment reference already used with different data",
            )

        return {
            "meter_number": existing_payment["meter_number"],
            "payment_reference": payment.payment_reference,
            "amount": existing_payment["amount"],
            "currency": existing_payment["currency"],
            "status": existing_payment["status"],
            "message": existing_payment["message"],
            "provider_reference": existing_payment["provider_reference"],
        }

    bill = BILLS.get(payment.meter_number)

    if bill is None:
        raise HTTPException(
            status_code=404,
            detail="Bill not found",
        )

    if bill["status"] == "PAID":
        raise HTTPException(
            status_code=409,
            detail="Bill has already been paid",
        )

    if payment.amount != bill["amount_due"]:
        raise HTTPException(
            status_code=422,
            detail="Payment amount does not match the bill amount",
        )

    # Process payment and save its result BEFORE simulating the timeout.
    # This allows the client to query the result even if the HTTP request times out.
    provider_reference = f"ELECTRO-{payment.payment_reference}"

    payment_record = {
        "meter_number": payment.meter_number,
        "amount": payment.amount,
        "currency": bill["currency"],
        "status": "CONFIRMED",
        "message": "Payment confirmed successfully",
        "provider_reference": provider_reference,
    }

    PAYMENTS[payment.payment_reference] = payment_record
    bill["status"] = "PAID"

    # Simulate a delayed response (12 seconds).
    # The client timeout is 10 seconds, but the payment is already recorded.
    if mock_scenario == "timeout":
        await asyncio.sleep(12)

    return {
        "meter_number": payment_record["meter_number"],
        "payment_reference": payment.payment_reference,
        "amount": payment_record["amount"],
        "currency": payment_record["currency"],
        "status": payment_record["status"],
        "message": payment_record["message"],
        "provider_reference": payment_record["provider_reference"],
    }