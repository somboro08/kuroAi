import base64
from pathlib import PurePosixPath
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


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
    stdin: str = Field(default="", max_length=262144)
    timeout_seconds: int = Field(default=30, ge=1, le=120)
    max_output_bytes: int = Field(default=262144, ge=1024, le=262144)

    @field_validator("cwd")
    @classmethod
    def workspace_relative_directory(cls, value: str) -> str:
        if (value != "/workspace" and not value.startswith("/workspace/")):
            raise ValueError("Working directory must stay inside /workspace")
        if chr(0) in value or any(part in {".", ".."} for part in value.split("/")):
            raise ValueError("Working directory must stay inside /workspace")
        return value


class ExecCommandResponse(BaseModel):
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    output_limited: bool


def validate_workspace_file_path(value: str) -> str:
    if not value or chr(0) in value or "\\\\" in value:
        raise ValueError("Invalid workspace file path")
    candidate = PurePosixPath(value)
    if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
        raise ValueError("File path must be relative to /workspace")
    normalized = candidate.as_posix()
    if normalized in {"", "."}:
        raise ValueError("A file path is required")
    return normalized


class WorkspaceFileWriteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=512)
    content_base64: str = Field(min_length=1, max_length=245760)

    @field_validator("path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        return validate_workspace_file_path(value)

    @field_validator("content_base64")
    @classmethod
    def valid_content(cls, value: str) -> str:
        try:
            decoded = base64.b64decode(value, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("File content must be valid base64") from exc
        if not decoded or len(decoded) > 180 * 1024:
            raise ValueError("File content must be between 1 byte and 180 KiB")
        return value


class WorkspaceFileReadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    path: str = Field(min_length=1, max_length=512)

    @field_validator("path")
    @classmethod
    def valid_path(cls, value: str) -> str:
        return validate_workspace_file_path(value)


class WorkspaceFileWriteResponse(BaseModel):
    path: str
    size_bytes: int


class WorkspaceFileReadResponse(BaseModel):
    path: str
    content_base64: str
    size_bytes: int


class OrphanWorkspaceCleanupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    referenced_workspace_ids: list[UUID] = Field(max_length=10000)
    dry_run: bool = True
