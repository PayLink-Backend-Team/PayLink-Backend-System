import asyncio
import logging
import os

from decimal import Decimal
from typing import Literal
from uuid import uuid4

import httpx

from fastapi import BackgroundTasks, FastAPI, Header, HTTPException
from fastapi import status

from pydantic import AnyHttpUrl, BaseModel, Field


# --------------------------------------------------
# Logging
# --------------------------------------------------

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


# --------------------------------------------------
# Configuration
# --------------------------------------------------

CALLBACK_DELAY_SECONDS = float(
    os.getenv("TOPUP_CALLBACK_DELAY_SECONDS", "120")
)


# --------------------------------------------------
# FastAPI Application
# --------------------------------------------------

app = FastAPI(
    title="TopUpNet Mock API",
    description="Mock asynchronous REST API for mobile top-up services",
    version="1.1.0",
)


# --------------------------------------------------
# In-Memory Payment Storage
# --------------------------------------------------

# Payments are stored using payment_reference as the key.
#
# Possible statuses:
# accepted -> success
# accepted -> failed

PAYMENTS: dict[str, dict] = {}


# --------------------------------------------------
# Payment Request Model
# --------------------------------------------------

class TopUpRequest(BaseModel):
    payment_reference: str = Field(min_length=1)

    mobile_number: str = Field(
        min_length=7,
        max_length=15,
        pattern=r"^\+?[0-9]+$",
    )

    amount: Decimal = Field(gt=0)

    currency: Literal["EGP"] = "EGP"

    callback_url: AnyHttpUrl


# --------------------------------------------------
# Accepted Payment Response Model
# --------------------------------------------------

class TopUpAcceptedResponse(BaseModel):
    payment_reference: str
    provider_reference: str
    status: Literal["accepted"]
    message: str


# --------------------------------------------------
# Callback Payload Model
# --------------------------------------------------

class TopUpCallback(BaseModel):
    callback_reference: str
    payment_reference: str
    provider_reference: str
    amount: Decimal
    currency: str
    status: Literal["success", "failed"]
    message: str


# --------------------------------------------------
# Health Check
# --------------------------------------------------

@app.get("/health")
def health_check():
    return {"status": "healthy"}


# --------------------------------------------------
# Process Payment and Send Callback
# --------------------------------------------------

async def process_topup(
    payment_reference: str,
    callback_url: str,
    mock_result: str,
):
    """
    Simulate asynchronous payment processing.

    After the configured delay:
    1. Update the payment status.
    2. Send the final result to PayLink.
    """

    await asyncio.sleep(CALLBACK_DELAY_SECONDS)

    payment = PAYMENTS.get(payment_reference)

    if payment is None:
        logger.error(
            "Payment %s disappeared before processing",
            payment_reference,
        )
        return

    # Determine final payment result
    final_status = mock_result

    message = (
        "Top-up completed successfully"
        if final_status == "success"
        else "Top-up failed"
    )

    # Update payment status before sending callback.
    # This allows PayLink to retrieve the final status
    # even if callback delivery fails.
    payment["status"] = final_status
    payment["message"] = message

    callback_data = TopUpCallback(
        callback_reference=payment["callback_reference"],
        payment_reference=payment_reference,
        provider_reference=payment["provider_reference"],
        amount=payment["amount"],
        currency=payment["currency"],
        status=final_status,
        message=message,
    )

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:

            response = await client.post(
                callback_url,
                json=callback_data.model_dump(mode="json"),
            )

            response.raise_for_status()

            logger.info(
                "Callback delivered successfully for payment %s",
                payment_reference,
            )

    except httpx.HTTPError as error:

        logger.error(
            "Callback delivery failed for payment %s: %s",
            payment_reference,
            error,
        )


# --------------------------------------------------
# Create Top-Up Request
# --------------------------------------------------

@app.post(
    "/api/v1/topups",
    response_model=TopUpAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_topup(
    payment: TopUpRequest,
    background_tasks: BackgroundTasks,
    mock_result: str = Header(
        default="success",
        alias="X-Mock-Result",
    ),
):

    # Validate mock result
    if mock_result not in ("success", "failed"):
        raise HTTPException(
            status_code=400,
            detail="Unsupported mock result",
        )

    payment_reference = payment.payment_reference

    # --------------------------------------------------
    # Idempotency Check
    # --------------------------------------------------

    existing_payment = PAYMENTS.get(payment_reference)

    if existing_payment is not None:

        # Same reference must not represent another payment.
        if (
            existing_payment["mobile_number"] != payment.mobile_number
            or existing_payment["amount"] != payment.amount
            or existing_payment["currency"] != payment.currency
        ):
            raise HTTPException(
                status_code=409,
                detail="Payment reference already used with different data",
            )

        # Return the existing payment without scheduling
        # another background task or sending another top-up.
        return TopUpAcceptedResponse(
            payment_reference=payment_reference,
            provider_reference=existing_payment["provider_reference"],
            status="accepted",
            message="Payment request already exists",
        )

    # --------------------------------------------------
    # Create Payment Record
    # --------------------------------------------------

    provider_reference = (
        f"TN-{uuid4().hex[:12].upper()}"
    )

    callback_reference = (
        f"TN-CB-{uuid4().hex[:12].upper()}"
    )

    PAYMENTS[payment_reference] = {
        "payment_reference": payment_reference,
        "provider_reference": provider_reference,
        "callback_reference": callback_reference,
        "mobile_number": payment.mobile_number,
        "amount": payment.amount,
        "currency": payment.currency,
        "status": "accepted",
        "message": "Top-up request accepted for processing",
    }

    logger.info(
        "Top-up request accepted: %s",
        payment_reference,
    )

    # --------------------------------------------------
    # Schedule Asynchronous Processing
    # --------------------------------------------------

    background_tasks.add_task(
        process_topup,
        payment_reference,
        str(payment.callback_url),
        mock_result,
    )

    # --------------------------------------------------
    # Return Immediately
    # --------------------------------------------------

    return TopUpAcceptedResponse(
        payment_reference=payment_reference,
        provider_reference=provider_reference,
        status="accepted",
        message="Top-up request accepted for processing",
    )


# --------------------------------------------------
# Get Payment Status
# --------------------------------------------------

@app.get("/api/v1/topups/{payment_reference}/status")
async def get_topup_status(
    payment_reference: str,
):

    payment = PAYMENTS.get(payment_reference)

    if payment is None:
        raise HTTPException(
            status_code=404,
            detail="Payment not found",
        )

    return {
        "payment_reference": payment["payment_reference"],
        "provider_reference": payment["provider_reference"],
        "status": payment["status"],
        "message": payment["message"],
    }