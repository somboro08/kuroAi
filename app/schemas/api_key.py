from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field

class ApiKeyCreate(BaseModel):
    project_id: UUID
    name: str = Field(min_length=1, max_length=150)

class ApiKeyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    project_id: UUID
    name: str
    key_prefix: str
    last_used_at: datetime | None
    is_active: bool
    created_at: datetime

class ApiKeyCreated(ApiKeyResponse):
    key: str
