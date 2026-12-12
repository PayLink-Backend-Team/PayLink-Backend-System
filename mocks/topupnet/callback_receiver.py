from decimal import Decimal
from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(
    title="PayLink Callback Receiver",
    description="Temporary server for testing TopUpNet callbacks",
)


@app.get("/health")
def health():
    return {"status": "healthy"}


class CallbackRequest(BaseModel):
    payment_reference: str
    provider_reference: str
    amount: Decimal
    currency: str
    status: Literal["success", "failed"]
    message: str


CALLBACKS = []


@app.post("/callback")
def receive_callback(callback: CallbackRequest):

    CALLBACKS.append(callback.model_dump(mode="json"))

    print("Callback received:")
    print(callback.model_dump())

    return {
        "received": True,
        "payment_reference": callback.payment_reference,
    }


@app.get("/callbacks")
def get_callbacks():
    return CALLBACKS
