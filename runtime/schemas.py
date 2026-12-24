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


class ExecCommandRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    argv: list[str] = Field(min_length=1, max_length=128)
    cwd: str = Field(default="/workspace", min_length=1, max_length=512)
    stdin: str = Field(default="", max_length=65536)
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    max_output_bytes: int = Field(default=262144, ge=1024, le=262144)


class ExecCommandResponse(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    output_limited: bool
