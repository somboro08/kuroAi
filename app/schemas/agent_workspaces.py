from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


WorkspaceTemplate = Literal["python", "node", "go"]


class AgentWorkspaceCreate(BaseModel):
    template: WorkspaceTemplate = "python"
    idle_timeout_seconds: int = Field(default=3600, ge=300, le=14400)


class AgentWorkspaceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    task_id: UUID
    project_id: UUID
    template: str
    status: str
    idle_timeout_seconds: int
    cpu_limit: str
    memory_limit_mb: int
    disk_limit_mb: int
    error_message: str | None
    expires_at: datetime
    created_at: datetime
    updated_at: datetime
    stopped_at: datetime | None
