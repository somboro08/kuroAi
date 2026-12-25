from uuid import UUID

from fastapi import APIRouter, HTTPException, status

from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.agent_tasks import AgentTaskCreate, AgentTaskResponse, AgentTaskStatusUpdate
from app.schemas.agent_tool_runs import AgentToolRunCreate, AgentToolRunResponse
from app.schemas.agent_workspaces import (
    AgentWorkspaceCreate,
    AgentWorkspaceResponse,
    AgentWorkspaceExecRequest,
    AgentWorkspaceExecResponse,
    AgentWorkspaceFileReadRequest,
    AgentWorkspaceFileReadResponse,
    AgentWorkspaceFileWriteRequest,
    AgentWorkspaceFileWriteResponse,
    AgentWorkspaceStorageResponse,
)
from app.services.agent_tasks import create_agent_task, get_agent_task, update_agent_task_status, record_agent_tool_run, list_agent_tool_runs
from app.services.rate_limit import enforce_request_limits
from app.services.agent_workspaces import (
    create_agent_workspace,
    get_agent_workspace,
    list_agent_workspaces,
    stop_agent_workspace,
    start_agent_workspace,
    execute_agent_workspace_command,
    read_agent_workspace_file,
    write_agent_workspace_file,
    heartbeat_agent_workspace,
    get_agent_workspace_storage,
)

router = APIRouter(prefix="/agent-tasks", tags=["agent tasks"])


@router.post("", response_model=AgentTaskResponse, status_code=201, summary="Create a budgeted coding-agent task")
async def create_task(data: AgentTaskCreate, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    await enforce_request_limits(principal, data.project_id, db)
    return create_agent_task(db, principal.user, data)


@router.get("/{task_id}", response_model=AgentTaskResponse, summary="Inspect an agent task budget")
def read_task(task_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    return get_agent_task(db, principal.user, task_id)


@router.patch("/{task_id}", response_model=AgentTaskResponse, summary="Complete or cancel an agent task")
def update_task(task_id: UUID, data: AgentTaskStatusUpdate, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    return update_agent_task_status(db, principal.user, task_id, data.status)



@router.post("/{task_id}/tools", response_model=AgentToolRunResponse, status_code=201, summary="Report a coding-agent tool execution")
async def create_tool_run(task_id: UUID, data: AgentToolRunCreate, principal: CurrentPrincipal, db: DbSession) -> AgentToolRunResponse:
    task = get_agent_task(db, principal.user, task_id)
    await enforce_request_limits(principal, task.project_id, db)
    return record_agent_tool_run(db, principal.user, task_id, data)


@router.get("/{task_id}/tools", response_model=list[AgentToolRunResponse], summary="List tool executions for an agent task")
def read_tool_runs(task_id: UUID, principal: CurrentPrincipal, db: DbSession) -> list[AgentToolRunResponse]:
    return list_agent_tool_runs(db, principal.user, task_id)



@router.post("/{task_id}/workspaces", response_model=AgentWorkspaceResponse, status_code=201, summary="Provision an isolated coding workspace")
async def create_workspace(task_id: UUID, data: AgentWorkspaceCreate, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceResponse:
    task = get_agent_task(db, principal.user, task_id)
    if principal.project_id is not None and principal.project_id != task.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found")
    await enforce_request_limits(principal, task.project_id, db)
    return create_agent_workspace(db, principal.user, task_id, data)


@router.get("/{task_id}/workspaces", response_model=list[AgentWorkspaceResponse], summary="List isolated coding workspaces")
def read_workspaces(task_id: UUID, principal: CurrentPrincipal, db: DbSession) -> list[AgentWorkspaceResponse]:
    task = get_agent_task(db, principal.user, task_id)
    if principal.project_id is not None and principal.project_id != task.project_id:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found")
    return list_agent_workspaces(db, principal.user, task_id)


@router.get("/workspaces/{workspace_id}", response_model=AgentWorkspaceResponse, summary="Inspect an isolated coding workspace")
def read_workspace(workspace_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    return workspace


@router.delete("/workspaces/{workspace_id}", response_model=AgentWorkspaceResponse, summary="Stop an isolated coding workspace")
def delete_workspace(workspace_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        from fastapi import HTTPException, status
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    return stop_agent_workspace(db, principal.user, workspace_id)


@router.post("/workspaces/{workspace_id}/start", response_model=AgentWorkspaceResponse, summary="Resume a stopped workspace with its persistent files")
async def start_workspace(workspace_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return start_agent_workspace(db, principal.user, workspace_id)

@router.post("/workspaces/{workspace_id}/exec", response_model=AgentWorkspaceExecResponse, summary="Execute a bounded command in an agent workspace")
async def execute_workspace(
    workspace_id: UUID,
    data: AgentWorkspaceExecRequest,
    principal: CurrentPrincipal,
    db: DbSession,
) -> AgentWorkspaceExecResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return execute_agent_workspace_command(db, principal.user, workspace_id, data)


@router.post("/workspaces/{workspace_id}/files/write", response_model=AgentWorkspaceFileWriteResponse, summary="Write a file in an agent workspace")
async def write_workspace_file(
    workspace_id: UUID,
    data: AgentWorkspaceFileWriteRequest,
    principal: CurrentPrincipal,
    db: DbSession,
) -> AgentWorkspaceFileWriteResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return write_agent_workspace_file(db, principal.user, workspace_id, data)


@router.post("/workspaces/{workspace_id}/files/read", response_model=AgentWorkspaceFileReadResponse, summary="Read a file in an agent workspace")
async def read_workspace_file(
    workspace_id: UUID,
    data: AgentWorkspaceFileReadRequest,
    principal: CurrentPrincipal,
    db: DbSession,
) -> AgentWorkspaceFileReadResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return read_agent_workspace_file(db, principal.user, workspace_id, data)



@router.get("/workspaces/{workspace_id}/storage", response_model=AgentWorkspaceStorageResponse, summary="Inspect workspace disk usage and quota status")
async def read_workspace_storage(workspace_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceStorageResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return get_agent_workspace_storage(db, principal.user, workspace_id)


@router.post("/workspaces/{workspace_id}/heartbeat", response_model=AgentWorkspaceResponse, summary="Renew an active workspace idle lease")
async def heartbeat_workspace(workspace_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentWorkspaceResponse:
    workspace = get_agent_workspace(db, principal.user, workspace_id)
    if principal.project_id is not None and principal.project_id != workspace.project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent workspace not found")
    await enforce_request_limits(principal, workspace.project_id, db)
    return heartbeat_agent_workspace(db, principal.user, workspace_id)
