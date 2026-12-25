from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    last_activity_at: datetime
    created_at: datetime
    updated_at: datetime
    stopped_at: datetime | None


class AgentWorkspaceExecRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    argv: list[str] = Field(min_length=1, max_length=128)
    cwd: str = Field(default="/workspace", min_length=1, max_length=512)
    stdin: str = Field(default="", max_length=262144)
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    max_output_bytes: int = Field(default=262144, ge=1024, le=262144)

    @field_validator("argv")
    @classmethod
    def valid_argv(cls, value: list[str]) -> list[str]:
        if not value or not value[0] or any(chr(0) in item or len(item) > 4096 for item in value):
            raise ValueError("Invalid command arguments")
        return value

    @field_validator("cwd")
    @classmethod
    def valid_cwd(cls, value: str) -> str:
        if (value != "/workspace" and not value.startswith("/workspace/")) or any(part in {".", ".."} for part in value.split("/")):
            raise ValueError("Working directory must stay inside /workspace")
        return value


class AgentWorkspaceExecResponse(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    output_limited: bool


def _validate_workspace_path(value: str) -> str:
    from pathlib import PurePosixPath

    if not value or chr(0) in value or "\\\\" in value:
        raise ValueError("Invalid workspace file path")
    path = PurePosixPath(value)
    if path.is_absolute() or any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("File path must be relative to /workspace")
    normalized = path.as_posix()
    if normalized in {"", "."}:
        raise ValueError("A file path is required")
    return normalized


class AgentWorkspaceFileWriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=512)
    content_base64: str = Field(min_length=1, max_length=245760)

    @field_validator("path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        return _validate_workspace_path(value)

    @field_validator("content_base64")
    @classmethod
    def valid_content(cls, value: str) -> str:
        import base64

        try:
            decoded = base64.b64decode(value, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("File content must be valid base64") from exc
        if not decoded or len(decoded) > 180 * 1024:
            raise ValueError("File content must be between 1 byte and 180 KiB")
        return value


class AgentWorkspaceFileReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=512)

    @field_validator("path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        return _validate_workspace_path(value)


class AgentWorkspaceFileWriteResponse(BaseModel):
    path: str
    size_bytes: int


class AgentWorkspaceFileReadResponse(BaseModel):
    path: str
    content_base64: str
    size_bytes: int


class AgentWorkspaceStorageResponse(BaseModel):
    workspace_id: UUID
    usage_bytes: int | None
    limit_bytes: int
    usage_percent: float | None
    measurement_available: bool
    near_limit: bool
    quota_enforced: bool
    reference_count: int | None
