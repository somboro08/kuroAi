from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.agent_task import AgentTask
from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.schemas.agent_tasks import AgentTaskCreate
from app.schemas.agent_tool_runs import AgentToolRunCreate
from app.services.agent_tasks import (
    create_agent_task,
    reserve_agent_task_iteration,
    settle_agent_task_iteration,
    record_agent_tool_run,
)


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def setup_project(db):
    user = User(fullname="Agent owner", email="agent-owner@example.test", password_hash="unused")
    organization = Organization(name="Agent workspace", owner=user)
    project = Project(name="Agent project", organization=organization)
    db.add(user)
    db.commit()
    return user, project


def test_agent_task_reserves_and_settles_budget_and_iterations():
    engine = make_db()
    with Session(engine) as db:
        user, project = setup_project(db)
        db.add(project)
        db.commit()
        task = create_agent_task(
            db,
            user,
            AgentTaskCreate(project_id=project.id, max_budget_fcfa=Decimal("100"), max_iterations=2),
        )

        reserved = reserve_agent_task_iteration(db, user, project.id, task.id, Decimal("20"))
        assert reserved == Decimal("20")
        current = db.get(AgentTask, task.id)
        assert current.iteration_count == 1
        assert current.reserved_fcfa == Decimal("20")

        settle_agent_task_iteration(db, task.id, Decimal("20"), Decimal("12"))
        current = db.get(AgentTask, task.id)
        assert current.spent_fcfa == Decimal("12")
        assert current.reserved_fcfa == Decimal("0")


def test_agent_task_rejects_budget_and_iteration_overruns():
    engine = make_db()
    with Session(engine) as db:
        user, project = setup_project(db)
        db.add(project)
        db.commit()
        task = create_agent_task(
            db,
            user,
            AgentTaskCreate(project_id=project.id, max_budget_fcfa=Decimal("10"), max_iterations=1),
        )
        with pytest.raises(HTTPException) as budget_error:
            reserve_agent_task_iteration(db, user, project.id, task.id, Decimal("11"))
        assert budget_error.value.status_code == 402

        reserve_agent_task_iteration(db, user, project.id, task.id, Decimal("10"))
        with pytest.raises(HTTPException) as iteration_error:
            reserve_agent_task_iteration(db, user, project.id, task.id, Decimal("0.01"))
        assert iteration_error.value.status_code == 429



def test_agent_tool_costs_are_attributed_and_count_toward_task_budget():
    engine = make_db()
    with Session(engine) as db:
        user, project = setup_project(db)
        db.add(project)
        db.commit()
        task = create_agent_task(
            db,
            user,
            AgentTaskCreate(project_id=project.id, max_budget_fcfa=Decimal("10"), max_iterations=5),
        )
        record_agent_tool_run(
            db,
            user,
            task.id,
            AgentToolRunCreate(tool_name="run_tests", duration_ms=1200, success=True, reported_cost_fcfa=Decimal("7")),
        )
        current = db.get(AgentTask, task.id)
        assert current.tool_cost_fcfa == Decimal("7")
        assert current.spent_fcfa == Decimal("7")
        record_agent_tool_run(
            db,
            user,
            task.id,
            AgentToolRunCreate(tool_name="read_file", duration_ms=40, success=True, reported_cost_fcfa=Decimal("4")),
        )
        current = db.get(AgentTask, task.id)
        assert current.tool_cost_fcfa == Decimal("11")
        assert current.spent_fcfa == Decimal("11")
        assert current.status == "budget_exhausted"
