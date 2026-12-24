from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentToolRunCreate(BaseModel):
    tool_name: str = Field(min_length=1, max_length=100)
    duration_ms: int = Field(ge=0, le=86_400_000)
    success: bool
    reported_cost_fcfa: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=6)
    metadata_json: dict[str, Any] | None = None

    @field_validator("tool_name")
    @classmethod
    def validate_tool_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("tool_name cannot be blank")
        return cleaned


class AgentToolRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    task_id: UUID
    tool_name: str
    duration_ms: int
    success: bool
    reported_cost_fcfa: Decimal
    metadata_json: dict[str, Any] | None
    created_at: datetime
