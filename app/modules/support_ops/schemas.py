from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class BlockActionRequest(BaseModel):
    reason: str = Field(..., min_length=3)
    actor_id: Optional[str] = None


class RefundApproveRequest(BaseModel):
    reason: str = Field(..., min_length=3)
    actor_id: Optional[str] = None


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: Optional[str]
    action_type: str
    entity_name: str
    entity_id: str
    old_values_json: Optional[str]
    new_values_json: Optional[str]
    created_at: datetime
