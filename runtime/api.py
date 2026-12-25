"""Private HTTP control plane for gVisor-backed KuroAI workspaces."""
import hmac
import logging
import os
import re
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, Header, HTTPException, status

from runtime.engine import DockerRuntime, RuntimeConflict, RuntimeExecutionError, RuntimeNotFound, RuntimeUnavailable
from runtime.schemas import CreateWorkspaceRequest, ExecCommandRequest, ExecCommandResponse, WorkspaceFileReadRequest, WorkspaceFileReadResponse, WorkspaceFileWriteRequest, WorkspaceFileWriteResponse, WorkspaceResponse, OrphanWorkspaceCleanupRequest

logger = logging.getLogger(__name__)
RUNTIME_ID_RE = re.compile(r"^[0-9a-f]{64}$")


def _configured_images() -> dict[str, str]:
    return {
        "python": os.getenv("RUNTIME_IMAGE_PYTHON", ""),
        "node": os.getenv("RUNTIME_IMAGE_NODE", ""),
        "go": os.getenv("RUNTIME_IMAGE_GO", ""),
    }


def create_app(*, engine=None, token: str | None = None) -> FastAPI:
    runtime_engine = engine or DockerRuntime(_configured_images())
    runtime_token = token if token is not None else os.getenv("RUNTIME_API_TOKEN", "")

    app = FastAPI(title="KuroAI Isolated Runtime", version="0.1.0", docs_url=None, redoc_url=None)
    app.state.runtime_engine = runtime_engine

    def authenticate(authorization: Annotated[str | None, Header()] = None):
        if not runtime_token:
            raise HTTPException(status_code=503, detail="Runtime authentication is not configured")
        scheme, _, supplied = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not supplied or not hmac.compare_digest(supplied, runtime_token):
            raise HTTPException(status_code=401, detail="Invalid runtime credentials")

    @app.get("/healthz")
    def health():
        ready = bool(runtime_engine.check_ready())
        return {"status": "ready" if ready else "not_ready", "isolation": "gvisor-runsc"}

    @app.get("/v1/storage/health")
    def read_storage_health(_: None = Depends(authenticate)):
        return runtime_engine.storage_health()

    @app.get("/v1/host/storage/health")
    def read_host_storage_health(_: None = Depends(authenticate)):
        return runtime_engine.host_storage_health()

    @app.post("/v1/maintenance/orphans")
    def cleanup_orphaned_workspaces(payload: OrphanWorkspaceCleanupRequest, _: None = Depends(authenticate)):
        try:
            return runtime_engine.cleanup_orphaned_workspaces(set(payload.referenced_workspace_ids), dry_run=payload.dry_run)
        except RuntimeUnavailable as exc:
            logger.warning("Orphan workspace scan failed: %s", exc)
            raise HTTPException(status_code=503, detail="Orphan workspace scan is unavailable") from exc

    @app.post("/v1/workspaces", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
    def create_workspace(payload: CreateWorkspaceRequest, _: None = Depends(authenticate)):
        try:
            container_id = runtime_engine.create(
                payload.workspace_id,
                payload.template,
                payload.idle_timeout_seconds,
                payload.resources,
            )
        except RuntimeConflict as exc:
            raise HTTPException(status_code=409, detail="Workspace already exists") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace runtime unavailable: %s", exc)
            raise HTTPException(status_code=503, detail="Isolated runtime is not ready") from exc
        return WorkspaceResponse(id=container_id, status="ready")


    @app.post("/v1/workspaces/{runtime_id}/exec", response_model=ExecCommandResponse)
    def execute_workspace_command(
        runtime_id: str,
        payload: ExecCommandRequest,
        _: None = Depends(authenticate),
    ):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            result = runtime_engine.exec_command(
                runtime_id,
                payload.argv,
                cwd=payload.cwd,
                stdin=payload.stdin,
                timeout_seconds=payload.timeout_seconds,
                max_output_bytes=payload.max_output_bytes,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace command execution failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace command could not be executed") from exc
        return result


    @app.post("/v1/workspaces/{runtime_id}/files/write", response_model=WorkspaceFileWriteResponse)
    def write_workspace_file(
        runtime_id: str,
        payload: WorkspaceFileWriteRequest,
        _: None = Depends(authenticate),
    ):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            return runtime_engine.write_file(runtime_id, payload.path, payload.content_base64)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeExecutionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace file write failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace file could not be written") from exc

    @app.post("/v1/workspaces/{runtime_id}/files/read", response_model=WorkspaceFileReadResponse)
    def read_workspace_file(
        runtime_id: str,
        payload: WorkspaceFileReadRequest,
        _: None = Depends(authenticate),
    ):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            return runtime_engine.read_file(runtime_id, payload.path)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeExecutionError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace file read failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace file could not be read") from exc

    @app.post("/v1/workspaces/{runtime_id}/stop", status_code=status.HTTP_204_NO_CONTENT)
    def stop_workspace(runtime_id: str, _: None = Depends(authenticate)):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            runtime_engine.stop(runtime_id)
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace stop failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace could not be stopped") from exc
        return None

    @app.post("/v1/workspaces/{runtime_id}/start", status_code=status.HTTP_204_NO_CONTENT)
    def start_workspace(runtime_id: str, _: None = Depends(authenticate)):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            runtime_engine.start(runtime_id)
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace start failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace could not be started") from exc
        return None

    @app.delete("/v1/workspaces/by-workspace/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_workspace_by_id(workspace_id: UUID, _: None = Depends(authenticate)):
        try:
            runtime_engine.delete_workspace(workspace_id)
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace orphan cleanup failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace could not be deleted") from exc
        return None

    @app.get("/v1/storage/workspaces/{workspace_id}")
    def read_workspace_storage_usage(workspace_id: UUID, _: None = Depends(authenticate)):
        try:
            return runtime_engine.storage_usage(workspace_id)
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace storage not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace storage usage unavailable: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace storage usage is unavailable") from exc

    @app.delete("/v1/workspaces/{runtime_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_workspace(runtime_id: str, _: None = Depends(authenticate)):
        if not RUNTIME_ID_RE.fullmatch(runtime_id):
            raise HTTPException(status_code=404, detail="Workspace not found")
        try:
            runtime_engine.delete(runtime_id)
        except RuntimeNotFound as exc:
            raise HTTPException(status_code=404, detail="Workspace not found") from exc
        except RuntimeUnavailable as exc:
            logger.warning("Workspace deletion failed: %s", exc)
            raise HTTPException(status_code=503, detail="Workspace could not be stopped") from exc
        return None

    return app


app = create_app()
