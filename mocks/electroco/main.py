import asyncio
import hashlib
import hmac
import os
import time
from typing import Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from pydantic import BaseModel, Field

app = FastAPI(
    title="ElectroCo Mock API",
    description="Mock server simulating ElectroCo electricity billing services",
    version="2.0.0",
)

SECRET = os.getenv("ELECTROCO_HMAC_SECRET", "local-dev-electroco-secret").encode()
MAX_CLOCK_SKEW_SECONDS = 300


async def verify_signature(
    request: Request,
    timestamp: str = Header(default="", alias="X-Timestamp"),
    signature: str = Header(default="", alias="X-Signature"),
):
    message = b"\n".join(
        [
            request.method.encode(),
            request.scope["raw_path"].split(b"?")[0],
            timestamp.encode(),
            await request.body(),
        ]
    )
    expected = hmac.new(SECRET, message, hashlib.sha256).hexdigest()
    fresh = timestamp.isdigit() and abs(time.time() - int(timestamp)) <= MAX_CLOCK_SKEW_SECONDS
    if not fresh or not hmac.compare_digest(expected.encode(), signature.encode()):
        raise HTTPException(status_code=401, detail="Invalid request signature")


SIGNED = [Depends(verify_signature)]


# Simulated bills
BILLS = {
    "100001": {
        "amountDuePiasters": 45000,
        "currency": "EGP",
        "billStatus": "UNPAID",
    },
    "100002": {
        "amountDuePiasters": 27550,
        "currency": "EGP",
        "billStatus": "UNPAID",
    },
}


# In-memory payment storage.
# This is sufficient for the mock server; data is reset on restart.
PAYMENTS: dict[str, dict] = {}


class BillInquiryResponse(BaseModel):
    meterId: str
    amountDuePiasters: int
    currency: str
    billStatus: str


class PaymentRequest(BaseModel):
    meterId: str = Field(min_length=1)
    amountPiasters: int = Field(gt=0, strict=True)
    transactionRef: str = Field(min_length=1)


class PaymentResponse(BaseModel):
    meterId: str
    transactionRef: str
    amountPiasters: int
    currency: str
    state: Literal["CONFIRMED"]
    message: str
    providerRef: str | None = None


class PaymentStatusResponse(BaseModel):
    transactionRef: str
    providerRef: str
    state: Literal["CONFIRMED"]
    message: str


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Bill Inquiry
@app.get(
    "/api/v2/bills/{meter_number}",
    dependencies=SIGNED,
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
        "meterId": meter_number,
        **bill,
    }


# Payment Status Inquiry
@app.get(
    "/api/v2/payments/{payment_reference}/status",
    dependencies=SIGNED,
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
        "transactionRef": payment_reference,
        "providerRef": payment["providerRef"],
        "state": payment["state"],
        "message": payment["message"],
    }


# Payment Submission
@app.post(
    "/api/v2/payments",
    dependencies=SIGNED,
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
    existing = PAYMENTS.get(payment.transactionRef)

    if existing:
        if (
            existing["meterId"] != payment.meterId
            or existing["amountPiasters"] != payment.amountPiasters
        ):
            raise HTTPException(
                status_code=409,
                detail="Payment reference already used with different data",
            )

        return existing

    bill = BILLS.get(payment.meterId)

    if bill is None:
        raise HTTPException(
            status_code=404,
            detail="Bill not found",
        )

    if bill["billStatus"] == "PAID":
        raise HTTPException(
            status_code=409,
            detail="Bill has already been paid",
        )

    if payment.amountPiasters != bill["amountDuePiasters"]:
        raise HTTPException(
            status_code=422,
            detail="Payment amount does not match the bill amount",
        )

    # Process payment and save its result BEFORE simulating the timeout.
    # This allows the client to query the result even if the HTTP request times out.
    payment_record = {
        "meterId": payment.meterId,
        "transactionRef": payment.transactionRef,
        "amountPiasters": payment.amountPiasters,
        "currency": bill["currency"],
        "state": "CONFIRMED",
        "message": "Payment confirmed successfully",
        "providerRef": f"ELECTRO-{payment.transactionRef}",
    }

    PAYMENTS[payment.transactionRef] = payment_record
    bill["billStatus"] = "PAID"

    # Simulate a delayed response (12 seconds).
    # The client timeout is 10 seconds, but the payment is already recorded.
    if mock_scenario == "timeout":
        await asyncio.sleep(12)

    return payment_record
