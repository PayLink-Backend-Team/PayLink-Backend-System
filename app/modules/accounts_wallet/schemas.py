from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class WalletSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    account_id: str
    currency: str
    available_balance: Decimal
    held_balance: Decimal


class AccountRegisterRequest(BaseModel):
    national_id: str = Field(..., min_length=5, max_length=20)
    phone_number: str = Field(..., min_length=6, max_length=20)
    email: str = Field(..., min_length=5, max_length=100)
    role: str = Field(default="CUSTOMER")


class AccountResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    national_id: Optional[str]
    phone_number: Optional[str]
    email: Optional[str]
    role: str
    verification_level: str
    status: str
    daily_spent_amount: Decimal
    created_at: datetime
    wallet: Optional[WalletSummary] = None


class TopUpRequest(BaseModel):
    amount: Decimal = Field(..., gt=0)
    transaction_reference: str = Field(..., min_length=3, max_length=64)
    description: Optional[str] = "Wallet Top-Up"


class LedgerEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    wallet_id: str
    payment_id: Optional[str]
    transaction_reference: str
    direction: str
    amount: Decimal
    balance_after: Decimal
    description: Optional[str]
    created_at: datetime
