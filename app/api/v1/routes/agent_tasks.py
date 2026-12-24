from uuid import UUID

from fastapi import APIRouter

from app.api.dependencies import CurrentPrincipal, DbSession
from app.schemas.agent_tasks import AgentTaskCreate, AgentTaskResponse, AgentTaskStatusUpdate
from app.services.agent_tasks import create_agent_task, get_agent_task, update_agent_task_status

router = APIRouter(prefix="/agent-tasks", tags=["agent tasks"])


@router.post("", response_model=AgentTaskResponse, status_code=201, summary="Create a budgeted coding-agent task")
def create_task(data: AgentTaskCreate, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    return create_agent_task(db, principal.user, data)


@router.get("/{task_id}", response_model=AgentTaskResponse, summary="Inspect an agent task budget")
def read_task(task_id: UUID, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    return get_agent_task(db, principal.user, task_id)


@router.patch("/{task_id}", response_model=AgentTaskResponse, summary="Complete or cancel an agent task")
def update_task(task_id: UUID, data: AgentTaskStatusUpdate, principal: CurrentPrincipal, db: DbSession) -> AgentTaskResponse:
    return update_agent_task_status(db, principal.user, task_id, data.status)
