from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AgentTaskCreate(BaseModel):
    project_id: UUID
    label: str = Field(default="Agent task", min_length=1, max_length=150)
    max_budget_fcfa: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    max_iterations: int = Field(default=20, ge=1, le=200)


class AgentTaskStatusUpdate(BaseModel):
    status: Literal["completed", "cancelled"]


class AgentTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    label: str
    max_budget_fcfa: Decimal
    spent_fcfa: Decimal
    reserved_fcfa: Decimal
    tool_cost_fcfa: Decimal
    max_iterations: int
    iteration_count: int
    status: str
    created_at: datetime
    updated_at: datetime
