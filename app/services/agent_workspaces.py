"""Workspace lifecycle control plane; code execution is delegated to a separate runtime."""
from datetime import datetime, timedelta, timezone
import logging
import os
import re
from uuid import UUID

import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.agent_task import AgentTask
from app.models.auth import Project, User
from app.models.agent_workspace import AgentWorkspace
from app.schemas.agent_workspaces import (
    AgentWorkspaceCreate,
    AgentWorkspaceExecRequest,
    AgentWorkspaceExecResponse,
    AgentWorkspaceFileReadRequest,
    AgentWorkspaceFileReadResponse,
    AgentWorkspaceFileWriteRequest,
    AgentWorkspaceFileWriteResponse,
)
from app.services.agent_tasks import get_agent_task


STOPPED_WORKSPACE_RETENTION_SECONDS = 24 * 60 * 60
logger = logging.getLogger(__name__)


def _provisioning_timeout_seconds() -> int:
    try:
        return min(3600, max(60, int(os.getenv("SANDBOX_PROVISIONING_TIMEOUT_SECONDS", "600"))))
    except ValueError:
        return 600


def _runtime_config() -> tuple[str, str]:
    settings = get_settings()
    base_url = settings.sandbox_runtime_url.strip().rstrip("/")
    token = settings.sandbox_runtime_token.get_secret_value() if settings.sandbox_runtime_token else ""
    if not base_url or not token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Isolated workspace runtime is not configured",
        )
    if not base_url.startswith(("https://", "http://")):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Invalid sandbox runtime URL")
    return base_url, token


def _runtime_request(method: str, path: str, base_url: str, token: str, payload: dict | None = None, *, request_timeout_seconds: float = 10.0) -> dict:
    try:
        with httpx.Client(timeout=httpx.Timeout(request_timeout_seconds, connect=3.0), follow_redirects=False) as client:
            response = client.request(
                method,
                f"{base_url}{path}",
                json=payload,
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
            response.raise_for_status()
            return response.json() if response.content else {}
    except (httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Isolated workspace runtime request failed",
        ) from exc


def create_agent_workspace(
    db: Session, user, task_id: UUID, data: AgentWorkspaceCreate
) -> AgentWorkspace:
    task = get_agent_task(db, user, task_id)
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")
    base_url, token = _runtime_config()

    locked_task = db.scalar(select(AgentTask).where(AgentTask.id == task.id).with_for_update())
    if locked_task is None or locked_task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")

    active = db.scalar(
        select(AgentWorkspace).where(
            AgentWorkspace.task_id == task.id,
            AgentWorkspace.status.in_(("provisioning", "ready", "stopped")),
        )
    )
    if active is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This agent task already has an active workspace")

    settings = get_settings()
    # Lock owner then project in a stable order to serialize admission on PostgreSQL.
    db.scalar(select(User.id).where(User.id == user.id).with_for_update())
    db.scalar(select(Project.id).where(Project.id == task.project_id).with_for_update())

    active_statuses = ("provisioning", "ready", "stopped")
    user_active = db.scalar(select(func.count()).select_from(AgentWorkspace).where(
        AgentWorkspace.created_by == user.id, AgentWorkspace.status.in_(active_statuses)
    )) or 0
    project_active = db.scalar(select(func.count()).select_from(AgentWorkspace).where(
        AgentWorkspace.project_id == task.project_id, AgentWorkspace.status.in_(active_statuses)
    )) or 0
    user_provisioning = db.scalar(select(func.count()).select_from(AgentWorkspace).where(
        AgentWorkspace.created_by == user.id, AgentWorkspace.status == "provisioning"
    )) or 0
    project_provisioning = db.scalar(select(func.count()).select_from(AgentWorkspace).where(
        AgentWorkspace.project_id == task.project_id, AgentWorkspace.status == "provisioning"
    )) or 0

    if user_active >= settings.sandbox_max_workspaces_per_user:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="User workspace limit reached")
    if project_active >= settings.sandbox_max_workspaces_per_project:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Project workspace limit reached")
    if user_provisioning >= settings.sandbox_max_provisioning_per_user:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="User workspace provisioning limit reached")
    if project_provisioning >= settings.sandbox_max_provisioning_per_project:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Project workspace provisioning limit reached")

    workspace = AgentWorkspace(
        task_id=task.id,
        project_id=task.project_id,
        created_by=user.id,
        template=data.template,
        status="provisioning",
        idle_timeout_seconds=data.idle_timeout_seconds,
        cpu_limit=settings.sandbox_default_cpu,
        memory_limit_mb=settings.sandbox_default_memory_mb,
        disk_limit_mb=settings.sandbox_default_disk_mb,
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=data.idle_timeout_seconds),
    )
    db.add(workspace)
    db.commit()
    db.refresh(workspace)

    try:
        result = _runtime_request(
            "POST",
            "/v1/workspaces",
            base_url,
            token,
            {
                "workspace_id": str(workspace.id),
                "template": workspace.template,
                "idle_timeout_seconds": workspace.idle_timeout_seconds,
                "resources": {
                    "cpu": workspace.cpu_limit,
                    "memory_mb": workspace.memory_limit_mb,
                    "disk_mb": workspace.disk_limit_mb,
                },
            },
        )
        if not isinstance(result, dict):
            raise ValueError("Sandbox runtime returned an invalid workspace response")
        runtime_id = result.get("id")
        runtime_status = result.get("status", "provisioning")
        if (
            not isinstance(runtime_id, str)
            or re.fullmatch(r"[A-Za-z0-9_-]{1,128}", runtime_id) is None
            or runtime_status not in {"provisioning", "ready"}
        ):
            raise ValueError("Sandbox runtime returned an invalid workspace response")
        workspace.runtime_id = runtime_id
        workspace.status = runtime_status
        db.commit()
        db.refresh(workspace)
        return workspace
    except (HTTPException, ValueError):
        db.rollback()
        workspace = db.get(AgentWorkspace, workspace.id)
        if workspace is not None:
            workspace.status = "failed"
            workspace.error_message = "Workspace provisioning failed; inspect the isolated runtime logs"
            db.commit()
        raise


def get_agent_workspace(db: Session, user, workspace_id: UUID) -> AgentWorkspace:
    workspace = db.scalar(
        select(AgentWorkspace)
        .join(AgentTask, AgentWorkspace.task_id == AgentTask.id)
        .where(
            AgentWorkspace.id == workspace_id,
            AgentWorkspace.created_by == user.id,
            AgentTask.created_by == user.id,
        )
    )
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    return workspace


def list_agent_workspaces(db: Session, user, task_id: UUID) -> list[AgentWorkspace]:
    task = get_agent_task(db, user, task_id)
    return list(db.scalars(
        select(AgentWorkspace)
        .where(AgentWorkspace.task_id == task.id, AgentWorkspace.created_by == user.id)
        .order_by(AgentWorkspace.created_at.desc())
    ).all())


def stop_agent_workspace(db: Session, user, workspace_id: UUID) -> AgentWorkspace:
    workspace = db.scalar(
        select(AgentWorkspace)
        .join(AgentTask, AgentWorkspace.task_id == AgentTask.id)
        .where(
            AgentWorkspace.id == workspace_id,
            AgentWorkspace.created_by == user.id,
            AgentTask.created_by == user.id,
        )
        .with_for_update()
    )
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    if workspace.status == "stopped":
        return workspace
    if workspace.status in {"expired", "failed"}:
        return workspace

    if workspace.runtime_id:
        base_url, token = _runtime_config()
        _runtime_request("POST", f"/v1/workspaces/{workspace.runtime_id}/stop", base_url, token)

    now = datetime.now(timezone.utc)
    workspace.status = "stopped"
    workspace.stopped_at = now
    workspace.expires_at = now + timedelta(seconds=STOPPED_WORKSPACE_RETENTION_SECONDS)
    db.commit()
    db.refresh(workspace)
    return workspace


def start_agent_workspace(db: Session, user, workspace_id: UUID) -> AgentWorkspace:
    workspace = db.scalar(select(AgentWorkspace).join(AgentTask, AgentWorkspace.task_id == AgentTask.id).where(AgentWorkspace.id == workspace_id, AgentWorkspace.created_by == user.id, AgentTask.created_by == user.id).with_for_update())
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    if workspace.status == "ready":
        return workspace
    if workspace.status != "stopped" or not workspace.runtime_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Workspace cannot be resumed")
    now = datetime.now(timezone.utc)
    expires_at = workspace.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Workspace retention period has expired")
    task = db.get(AgentTask, workspace.task_id)
    if task is None or task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")
    base_url, token = _runtime_config()
    _runtime_request("POST", f"/v1/workspaces/{workspace.runtime_id}/start", base_url, token)
    workspace.status = "ready"
    workspace.stopped_at = None
    workspace.last_activity_at = now
    workspace.expires_at = now + timedelta(seconds=workspace.idle_timeout_seconds)
    db.commit()
    db.refresh(workspace)
    return workspace





def _require_ready_workspace(db: Session, user, workspace_id: UUID) -> AgentWorkspace:
    workspace = get_agent_workspace(db, user, workspace_id)
    if workspace.status != "ready" or not workspace.runtime_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent workspace is not ready")
    task = db.get(AgentTask, workspace.task_id)
    if task is None or task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")
    return workspace


def get_agent_workspace_storage(db: Session, user, workspace_id: UUID):
    """Return owner-scoped storage telemetry without exposing the private runtime credentials."""
    from app.schemas.agent_workspaces import AgentWorkspaceStorageResponse

    workspace = get_agent_workspace(db, user, workspace_id)
    if workspace.status not in {"ready", "stopped"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Workspace storage is not available")
    base_url, token = _runtime_config()
    result = _runtime_request(
        "GET",
        f"/v1/storage/workspaces/{workspace.id}",
        base_url,
        token,
    )
    if not isinstance(result, dict):
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid storage response from isolated runtime")
    usage = result.get("usage_bytes")
    measured = result.get("measurement_available") is True and isinstance(usage, int) and usage >= 0
    limit_bytes = workspace.disk_limit_mb * 1024 * 1024
    percent = round((usage / limit_bytes) * 100, 2) if measured and limit_bytes > 0 else None
    try:
        return AgentWorkspaceStorageResponse(
            workspace_id=workspace.id,
            usage_bytes=usage if measured else None,
            limit_bytes=limit_bytes,
            usage_percent=percent,
            measurement_available=measured,
            near_limit=bool(percent is not None and percent >= 80),
            quota_enforced=result.get("quota_enforced") is True,
            reference_count=result.get("reference_count") if isinstance(result.get("reference_count"), int) and result.get("reference_count") >= 0 else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid storage response from isolated runtime") from exc


def execute_agent_workspace_command(
    db: Session, user, workspace_id: UUID, data: AgentWorkspaceExecRequest
) -> AgentWorkspaceExecResponse:
    workspace = _require_ready_workspace(db, user, workspace_id)
    base_url, token = _runtime_config()
    result = _runtime_request(
        "POST",
        f"/v1/workspaces/{workspace.runtime_id}/exec",
        base_url,
        token,
        data.model_dump(),
        request_timeout_seconds=data.timeout_seconds + 5,
    )
    try:
        return AgentWorkspaceExecResponse.model_validate(result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid response from isolated runtime") from exc


def write_agent_workspace_file(
    db: Session, user, workspace_id: UUID, data: AgentWorkspaceFileWriteRequest
) -> AgentWorkspaceFileWriteResponse:
    workspace = _require_ready_workspace(db, user, workspace_id)
    base_url, token = _runtime_config()
    result = _runtime_request(
        "POST",
        f"/v1/workspaces/{workspace.runtime_id}/files/write",
        base_url,
        token,
        data.model_dump(),
        request_timeout_seconds=35,
    )
    try:
        return AgentWorkspaceFileWriteResponse.model_validate(result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid response from isolated runtime") from exc


def read_agent_workspace_file(
    db: Session, user, workspace_id: UUID, data: AgentWorkspaceFileReadRequest
) -> AgentWorkspaceFileReadResponse:
    workspace = _require_ready_workspace(db, user, workspace_id)
    base_url, token = _runtime_config()
    result = _runtime_request(
        "POST",
        f"/v1/workspaces/{workspace.runtime_id}/files/read",
        base_url,
        token,
        data.model_dump(),
        request_timeout_seconds=35,
    )
    try:
        return AgentWorkspaceFileReadResponse.model_validate(result)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Invalid response from isolated runtime") from exc



def cleanup_expired_agent_workspaces(db: Session, *, batch_size: int = 25) -> int:
    """Permanently delete expired workspaces and retained stopped workspaces; retry failures."""
    now = datetime.now(timezone.utc)
    expired = list(
        db.scalars(
            select(AgentWorkspace)
            .where(
                AgentWorkspace.status.in_(("provisioning", "ready", "stopped")),
                or_(
                    AgentWorkspace.expires_at <= now,
                    (AgentWorkspace.status == "provisioning")
                    & (AgentWorkspace.created_at <= now - timedelta(seconds=_provisioning_timeout_seconds())),
                ),
            )
            .order_by(AgentWorkspace.expires_at.asc())
            .limit(batch_size)
            .with_for_update()
        ).all()
    )
    cleaned = 0
    for workspace in expired:
        try:
            base_url, token = _runtime_config()
            # Workspace-ID cleanup also catches storage created before a container ID was returned.
            _runtime_request("DELETE", f"/v1/workspaces/by-workspace/{workspace.id}", base_url, token)
        except HTTPException as exc:
            # Do not mark it expired until the runtime confirms deletion.
            logger.warning("Workspace cleanup failed; retrying workspace_id=%s status=%s http_status=%s", workspace.id, workspace.status, exc.status_code)
            db.rollback()
            continue
        if workspace.status == "provisioning":
            created_at = workspace.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            logger.warning("Expired stuck workspace provisioning workspace_id=%s age_seconds=%s", workspace.id, int((now - created_at).total_seconds()))
        workspace.status = "expired"
        workspace.stopped_at = now
        workspace.error_message = None
        db.commit()
        cleaned += 1
    return cleaned



def heartbeat_agent_workspace(db: Session, user, workspace_id: UUID) -> AgentWorkspace:
    """Renew the idle lease for an owned, ready workspace after verified activity."""
    workspace = db.scalar(
        select(AgentWorkspace)
        .join(AgentTask, AgentWorkspace.task_id == AgentTask.id)
        .where(
            AgentWorkspace.id == workspace_id,
            AgentWorkspace.created_by == user.id,
            AgentTask.created_by == user.id,
        )
        .with_for_update()
    )
    if workspace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    task = db.get(AgentTask, workspace.task_id)
    now = datetime.now(timezone.utc)
    if workspace.status != "ready" or not workspace.runtime_id or task is None or task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent workspace is not active")
    expires_at = workspace.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= now:
        raise HTTPException(status_code=status.HTTP_410_GONE, detail="Agent workspace has expired")
    workspace.last_activity_at = now
    workspace.expires_at = now + timedelta(seconds=workspace.idle_timeout_seconds)
    db.commit()
    db.refresh(workspace)
    return workspace


def cleanup_orphaned_runtime_workspaces(db: Session, *, dry_run: bool = False) -> dict:
    """Reconcile runtime Docker resources against the complete control-plane workspace registry."""
    base_url, token = _runtime_config()
    referenced_ids = list(db.scalars(select(AgentWorkspace.id)).all())
    if not referenced_ids and not dry_run and os.getenv("SANDBOX_ORPHAN_CLEANUP_ALLOW_EMPTY_REGISTRY", "false").lower() != "true":
        raise HTTPException(status_code=409, detail="Refusing destructive orphan cleanup with an empty workspace registry")
    result = _runtime_request(
        "POST",
        "/v1/maintenance/orphans",
        base_url,
        token,
        {"referenced_workspace_ids": [str(workspace_id) for workspace_id in referenced_ids], "dry_run": dry_run},
        request_timeout_seconds=60.0,
    )
    if not isinstance(result, dict):
        raise HTTPException(status_code=502, detail="Runtime returned an invalid orphan cleanup report")
    return result
