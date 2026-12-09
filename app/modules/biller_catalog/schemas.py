from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, ConfigDict, Field


class ServiceCreateRequest(BaseModel):
    biller_id: str
    service_code: str
    name: str
    min_amount: Decimal = Field(default=Decimal("5.00"), ge=0)
    max_amount: Decimal = Field(default=Decimal("10000.00"), gt=0)
    required_field_name: str = "bill_reference"
    fee_type: str = "FIXED"  # FIXED, PERCENTAGE, TIERED
    base_amount: Optional[Decimal] = Decimal("2.50")
    percentage_rate: Optional[Decimal] = None
    min_fee: Optional[Decimal] = None


class ServiceUpdateRequest(BaseModel):
    name: Optional[str] = None
    min_amount: Optional[Decimal] = None
    max_amount: Optional[Decimal] = None
    is_active: Optional[bool] = None


class ServiceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    biller_id: str
    service_code: str
    name: str
    min_amount: Decimal
    max_amount: Decimal
    required_field_name: str
    is_active: bool


class BillerCreateRequest(BaseModel):
    code: str
    name: str
    protocol: str = "REST"


class BillerUpdateRequest(BaseModel):
    name: Optional[str] = None
    protocol: Optional[str] = None
    is_active: Optional[bool] = None


class BillerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    code: str
    name: str
    protocol: str
    is_active: bool
    services: List[ServiceResponse] = []


class ConfigUpdateRequest(BaseModel):
    config_value: str
    description: Optional[str] = None


class ConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    config_key: str
    config_value: str
    description: Optional[str] = None
