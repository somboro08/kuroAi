from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.agent_tasks import AgentTaskCreate, AgentTaskResponse, AgentTaskStatusUpdate
from app.schemas.agent_tool_runs import AgentToolRunCreate, AgentToolRunResponse
from app.services.agent_tasks import create_agent_task, get_agent_task, update_agent_task_status, record_agent_tool_run, list_agent_tool_runs
from app.services.rate_limit import enforce_request_limits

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
