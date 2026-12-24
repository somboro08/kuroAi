from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceResources(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    cpu: float = Field(gt=0, le=4, strict=False)
    memory_mb: int = Field(ge=128, le=4096)
    disk_mb: int = Field(ge=128, le=4096)


class CreateWorkspaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    workspace_id: UUID = Field(strict=False)
    template: Literal["python", "node", "go"]
    idle_timeout_seconds: int = Field(ge=300, le=14400)
    resources: WorkspaceResources


class WorkspaceResponse(BaseModel):
    id: str
    status: Literal["ready"]
