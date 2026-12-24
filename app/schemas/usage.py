from datetime import datetime
from decimal import Decimal
from uuid import UUID
from pydantic import BaseModel, ConfigDict

class UsageLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    api_key_id: UUID | None
    project_id: UUID | None
    agent_task_id: UUID | None = None
    model: str
    provider: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    latency_ms: int
    provider_cost: Decimal
    customer_price: Decimal
    status: str
    tool_calls_count: int = 0
    cache_hit: bool = False
    created_at: datetime

class UsagePageResponse(BaseModel):
    items: list[UsageLogResponse]
    page: int
    page_size: int
    total: int
    pages: int

class UsageBreakdown(BaseModel):
    request_count: int
    total_tokens: int
    provider_cost: Decimal
    customer_price: Decimal
    average_latency_ms: float

class UsageSummaryResponse(UsageBreakdown):
    by_model: dict[str, UsageBreakdown]
    by_provider: dict[str, UsageBreakdown]
