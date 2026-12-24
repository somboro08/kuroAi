from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.agent_task import AgentTask
from app.models.agent_workspace import AgentWorkspace
from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.schemas.agent_tasks import AgentTaskCreate
from app.schemas.agent_workspaces import AgentWorkspaceCreate
from app.services.agent_tasks import create_agent_task
from app.services import agent_workspaces as workspace_service


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def setup_task(db):
    user = User(fullname="Workspace owner", email=f"{uuid4()}@example.test", password_hash="unused")
    organization = Organization(name="Workspace organization", owner=user)
    project = Project(name="Workspace project", organization=organization)
    db.add(user)
    db.commit()
    db.add(project)
    db.commit()
    task = create_agent_task(
        db,
        user,
        AgentTaskCreate(project_id=project.id, max_budget_fcfa=Decimal("100"), max_iterations=5),
    )
    return user, task


def test_workspace_provisioning_uses_server_selected_resource_limits(monkeypatch):
    engine = make_db()
    calls = []

    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda method, path, base, token, payload=None: (
            calls.append((method, path, payload)) or {"id": "runner-workspace_123", "status": "ready"}
        ),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(
            db, user, task.id, AgentWorkspaceCreate(template="python", idle_timeout_seconds=1800)
        )

        assert workspace.status == "ready"
        assert workspace.runtime_id == "runner-workspace_123"
        assert workspace.cpu_limit == "1"
        assert workspace.memory_limit_mb == 1024
        assert workspace.disk_limit_mb == 2048
        assert calls[0][0:2] == ("POST", "/v1/workspaces")
        assert calls[0][2]["workspace_id"] == str(workspace.id)
        assert "command" not in calls[0][2]
        assert workspace_service.list_agent_workspaces(db, user, task.id)[0].id == workspace.id


def test_workspace_requires_configured_external_runtime(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(
        workspace_service,
        "_runtime_config",
        lambda: (_ for _ in ()).throw(HTTPException(status_code=503, detail="runtime unavailable")),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        with pytest.raises(HTTPException) as error:
            workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        assert error.value.status_code == 503
        assert db.query(AgentWorkspace).count() == 0


def test_workspace_isolation_checks_owner_and_stops_runtime(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda method, path, base, token, payload=None: (
            calls.append((method, path)) or {"id": "runner-456", "status": "ready"}
        ),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        other_user = User(fullname="Other", email=f"{uuid4()}@example.test", password_hash="unused")
        db.add(other_user)
        db.commit()
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())

        with pytest.raises(HTTPException) as error:
            workspace_service.get_agent_workspace(db, other_user, workspace.id)
        assert error.value.status_code == 404

        stopped = workspace_service.stop_agent_workspace(db, user, workspace.id)
        assert stopped.status == "stopped"
        assert stopped.stopped_at is not None
        assert calls[-1] == ("DELETE", "/v1/workspaces/runner-456")


def test_only_one_live_workspace_is_allowed_per_task(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda *args, **kwargs: {"id": "runner-live", "status": "provisioning"},
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        with pytest.raises(HTTPException) as error:
            workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        assert error.value.status_code == 409


def test_failed_runtime_provisioning_is_recorded(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda *args, **kwargs: (_ for _ in ()).throw(HTTPException(status_code=502, detail="runner down")),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        with pytest.raises(HTTPException):
            workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        failed = db.query(AgentWorkspace).one()
        assert failed.status == "failed"
        assert failed.runtime_id is None



def test_expired_workspace_is_deleted_from_runtime_and_marked_expired(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda method, path, base, token, payload=None: (
            calls.append((method, path))
            or ({"id": "runner-expired", "status": "ready"} if method == "POST" else {})
        ),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        workspace.expires_at = workspace.created_at.replace(year=workspace.created_at.year - 1)
        db.commit()

        cleaned = workspace_service.cleanup_expired_agent_workspaces(db)

        assert cleaned == 1
        assert workspace.status == "expired"
        assert workspace.stopped_at is not None
        assert calls == [("POST", "/v1/workspaces"), ("DELETE", "/v1/workspaces/runner-expired")]


def test_expired_workspace_is_not_marked_expired_when_runtime_delete_fails(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda method, path, base, token, payload=None: (
            {"id": "runner-stuck", "status": "ready"}
            if method == "POST"
            else (_ for _ in ()).throw(HTTPException(status_code=502, detail="runner down"))
        ),
    )

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(
            db, user, task.id, AgentWorkspaceCreate()
        )
        workspace.expires_at = workspace.created_at.replace(year=workspace.created_at.year - 1)
        db.commit()

        cleaned = workspace_service.cleanup_expired_agent_workspaces(db)

        assert cleaned == 0
        assert workspace.status == "ready"
        assert workspace.stopped_at is None
