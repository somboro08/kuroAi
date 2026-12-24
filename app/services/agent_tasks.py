"""Ownership, budget and iteration controls for external coding-agent clients."""
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.agent_task import AgentTask
from app.models.agent_tool_run import AgentToolRun
from app.models.auth import Organization, Project, User
from app.schemas.agent_tasks import AgentTaskCreate
from app.schemas.agent_tool_runs import AgentToolRunCreate


def create_agent_task(db: Session, user: User, data: AgentTaskCreate) -> AgentTask:
    project = db.scalar(
        select(Project)
        .join(Organization, Project.organization_id == Organization.id)
        .where(Project.id == data.project_id, Organization.owner_id == user.id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    task = AgentTask(
        project_id=project.id,
        created_by=user.id,
        label=data.label.strip(),
        max_budget_fcfa=data.max_budget_fcfa,
        max_iterations=data.max_iterations,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def get_agent_task(db: Session, user: User, task_id: UUID) -> AgentTask:
    task = db.scalar(
        select(AgentTask)
        .join(Project, AgentTask.project_id == Project.id)
        .join(Organization, Project.organization_id == Organization.id)
        .where(AgentTask.id == task_id, Organization.owner_id == user.id)
    )
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found")
    return task


def update_agent_task_status(db: Session, user: User, task_id: UUID, new_status: str) -> AgentTask:
    task = get_agent_task(db, user, task_id)
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is no longer active")
    task.status = new_status
    db.commit()
    db.refresh(task)
    return task


def reserve_agent_task_iteration(
    db: Session,
    user: User,
    project_id: UUID,
    task_id: UUID,
    estimated_cost: Decimal,
) -> Decimal:
    task = db.scalar(select(AgentTask).where(AgentTask.id == task_id).with_for_update())
    if task is None or task.created_by != user.id or task.project_id != project_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found for this project")
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")
    if task.iteration_count >= task.max_iterations:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Agent task iteration limit reached")
    if task.spent_fcfa + task.reserved_fcfa + estimated_cost > task.max_budget_fcfa:
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Agent task budget would be exceeded")
    task.iteration_count += 1
    task.reserved_fcfa += estimated_cost
    db.commit()
    return estimated_cost


def settle_agent_task_iteration(
    db: Session,
    task_id: UUID,
    reserved_cost: Decimal,
    actual_cost: Decimal,
) -> None:
    task = db.scalar(select(AgentTask).where(AgentTask.id == task_id).with_for_update())
    if task is None:
        return
    task.reserved_fcfa = max(Decimal("0"), task.reserved_fcfa - reserved_cost)
    task.spent_fcfa += max(Decimal("0"), actual_cost)
    if task.spent_fcfa + task.reserved_fcfa >= task.max_budget_fcfa:
        task.status = "budget_exhausted"
    db.commit()



def record_agent_tool_run(db: Session, user: User, task_id: UUID, data: AgentToolRunCreate) -> AgentToolRun:
    owned_task = get_agent_task(db, user, task_id)
    task = db.scalar(select(AgentTask).where(AgentTask.id == owned_task.id).with_for_update())
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Agent task not found")
    if task.status != "active":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Agent task is not active")
    task.tool_cost_fcfa += data.reported_cost_fcfa
    task.spent_fcfa += data.reported_cost_fcfa
    if task.spent_fcfa + task.reserved_fcfa >= task.max_budget_fcfa:
        task.status = "budget_exhausted"
    run = AgentToolRun(
        task_id=task.id,
        tool_name=data.tool_name.strip(),
        duration_ms=data.duration_ms,
        success=data.success,
        reported_cost_fcfa=data.reported_cost_fcfa,
        metadata_json=data.metadata_json,
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    return run


def list_agent_tool_runs(db: Session, user: User, task_id: UUID) -> list[AgentToolRun]:
    task = get_agent_task(db, user, task_id)
    return list(db.scalars(
        select(AgentToolRun).where(AgentToolRun.task_id == task.id).order_by(AgentToolRun.created_at.desc())
    ).all())
