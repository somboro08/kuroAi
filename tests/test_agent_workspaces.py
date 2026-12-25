from datetime import timedelta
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
        assert calls[-1] == ("POST", "/v1/workspaces/runner-456/stop")


def test_workspace_admission_caps_active_workspaces_per_user(monkeypatch):
    from app.core.config import Settings
    engine = make_db()
    monkeypatch.setattr(workspace_service, "get_settings", lambda: Settings(sandbox_max_workspaces_per_user=1))
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(workspace_service, "_runtime_request", lambda *args, **kwargs: {"id": f"runner-{uuid4()}", "status": "ready"})
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        second = create_agent_task(db, user, AgentTaskCreate(project_id=task.project_id, max_budget_fcfa=Decimal("100"), max_iterations=5))
        with pytest.raises(HTTPException) as error:
            workspace_service.create_agent_workspace(db, user, second.id, AgentWorkspaceCreate())
        assert error.value.status_code == 429
        assert error.value.detail == "User workspace limit reached"


def test_workspace_admission_caps_simultaneous_provisioning_per_user(monkeypatch):
    from app.core.config import Settings
    engine = make_db()
    monkeypatch.setattr(workspace_service, "get_settings", lambda: Settings(sandbox_max_provisioning_per_user=1))
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(workspace_service, "_runtime_request", lambda *args, **kwargs: {"id": f"runner-{uuid4()}", "status": "provisioning"})
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        second = create_agent_task(db, user, AgentTaskCreate(project_id=task.project_id, max_budget_fcfa=Decimal("100"), max_iterations=5))
        with pytest.raises(HTTPException) as error:
            workspace_service.create_agent_workspace(db, user, second.id, AgentWorkspaceCreate())
        assert error.value.status_code == 429
        assert error.value.detail == "User workspace provisioning limit reached"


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
        assert calls == [("POST", "/v1/workspaces"), ("DELETE", f"/v1/workspaces/by-workspace/{workspace.id}")]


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


def test_workspace_exec_is_proxied_only_for_owner_and_active_task(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda method, path, base, token, payload=None, **kwargs: (
            calls.append((method, path, payload, kwargs))
            or ({"id": "runner-workspace_123", "status": "ready"} if path == "/v1/workspaces" else {
                "exit_code": 0,
                "stdout": "ok",
                "stderr": "",
                "duration_ms": 12,
                "timed_out": False,
                "output_limited": False,
            })
        ),
    )
    from app.schemas.agent_workspaces import AgentWorkspaceExecRequest

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        result = workspace_service.execute_agent_workspace_command(
            db, user, workspace.id,
            AgentWorkspaceExecRequest(argv=["python", "-c", "print('ok')"], timeout_seconds=20),
        )
        assert result.stdout == "ok"
        assert calls[-1][0:2] == ("POST", "/v1/workspaces/runner-workspace_123/exec")
        assert calls[-1][3]["request_timeout_seconds"] == 25


def test_workspace_file_read_write_proxy_validates_owner_and_payload(monkeypatch):
    import base64

    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))

    def fake_request(method, path, base, token, payload=None, **kwargs):
        calls.append((method, path, payload))
        if path == "/v1/workspaces":
            return {"id": "runner-workspace_123", "status": "ready"}
        if path.endswith("/write"):
            return {"path": payload["path"], "size_bytes": len(base64.b64decode(payload["content_base64"]))}
        raw = b"hello"
        return {"path": payload["path"], "content_base64": base64.b64encode(raw).decode("ascii"), "size_bytes": len(raw)}

    monkeypatch.setattr(workspace_service, "_runtime_request", fake_request)
    from app.schemas.agent_workspaces import AgentWorkspaceFileReadRequest, AgentWorkspaceFileWriteRequest

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        write = workspace_service.write_agent_workspace_file(
            db, user, workspace.id,
            AgentWorkspaceFileWriteRequest(path="src/main.py", content_base64=base64.b64encode(b"print(1)").decode("ascii")),
        )
        read = workspace_service.read_agent_workspace_file(
            db, user, workspace.id, AgentWorkspaceFileReadRequest(path="src/main.py"),
        )
        assert write.size_bytes == 8
        assert base64.b64decode(read.content_base64) == b"hello"
        assert calls[-2][1].endswith("/files/write")
        assert calls[-1][1].endswith("/files/read")


def test_workspace_exec_rejects_non_owner_and_non_ready_workspace(monkeypatch):
    engine = make_db()
    from app.schemas.agent_workspaces import AgentWorkspaceExecRequest

    with Session(engine) as db:
        user, task = setup_task(db)
        other = User(fullname="Not owner", email=f"{uuid4()}@example.test", password_hash="unused")
        db.add(other)
        db.commit()
        workspace = AgentWorkspace(
            task_id=task.id,
            project_id=task.project_id,
            created_by=user.id,
            template="python",
            status="provisioning",
            runtime_id="runner-not-ready",
            idle_timeout_seconds=1800,
            cpu_limit="1",
            memory_limit_mb=1024,
            disk_limit_mb=2048,
            expires_at=task.created_at,
        )
        db.add(workspace)
        db.commit()
        with pytest.raises(HTTPException) as error:
            workspace_service.execute_agent_workspace_command(
                db, user, workspace.id, AgentWorkspaceExecRequest(argv=["id"]),
            )
        assert error.value.status_code == 409
        with pytest.raises(HTTPException) as error:
            workspace_service.execute_agent_workspace_command(
                db, other, workspace.id, AgentWorkspaceExecRequest(argv=["id"]),
            )
        assert error.value.status_code == 404


def test_workspace_heartbeat_renews_idle_lease_and_rejects_expired(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(
        workspace_service,
        "_runtime_request",
        lambda *args, **kwargs: {"id": "runner-heartbeat", "status": "ready"},
    )
    from datetime import datetime, timedelta, timezone

    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate(idle_timeout_seconds=900))
        previous_expiry = workspace.expires_at
        renewed = workspace_service.heartbeat_agent_workspace(db, user, workspace.id)
        assert renewed.last_activity_at is not None
        assert renewed.expires_at > previous_expiry
        assert renewed.expires_at - renewed.last_activity_at == timedelta(seconds=900)

        renewed.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()
        with pytest.raises(HTTPException) as error:
            workspace_service.heartbeat_agent_workspace(db, user, workspace.id)
        assert error.value.status_code == 410


def test_stopped_workspace_can_resume_with_same_runtime_volume(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(workspace_service, "_runtime_request", lambda method, path, base, token, payload=None: (calls.append((method, path)) or {"id": "runner-resume", "status": "ready"}))
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        workspace_service.stop_agent_workspace(db, user, workspace.id)
        resumed = workspace_service.start_agent_workspace(db, user, workspace.id)
        assert resumed.status == "ready" and resumed.runtime_id == "runner-resume"
        assert resumed.stopped_at is None
        assert calls[-1] == ("POST", "/v1/workspaces/runner-resume/start")


def test_stopped_workspace_gets_retention_deadline_and_is_deleted_afterward(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(workspace_service, "_runtime_request", lambda method, path, base, token, payload=None: (calls.append((method, path)) or ({"id": "runner-retained", "status": "ready"} if method == "POST" else {})))
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        stopped = workspace_service.stop_agent_workspace(db, user, workspace.id)
        assert stopped.status == "stopped"
        assert stopped.expires_at > stopped.stopped_at
        stopped.expires_at = stopped.stopped_at - timedelta(seconds=1)
        db.commit()
        assert workspace_service.cleanup_expired_agent_workspaces(db) == 1
        assert workspace.status == "expired"
        assert calls[-1] == ("DELETE", f"/v1/workspaces/by-workspace/{workspace.id}")


def test_workspace_storage_is_owner_scoped_and_reports_unknown_usage(monkeypatch):
    engine = make_db()
    calls = []
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    def fake_request(method, path, base, token, payload=None, **kwargs):
        calls.append((method, path, base, token))
        if path == "/v1/workspaces":
            return {"id": "runner-storage", "status": "ready"}
        return {
            "workspace_id": path.rsplit("/", 1)[-1],
            "usage_bytes": None,
            "reference_count": 1,
            "measurement_available": False,
            "quota_enforced": True,
        }
    monkeypatch.setattr(workspace_service, "_runtime_request", fake_request)
    from app.models.auth import User
    with Session(engine) as db:
        user, task = setup_task(db)
        other = User(fullname="Other owner", email=f"{uuid4()}@example.test", password_hash="unused")
        db.add(other)
        db.commit()
        workspace = workspace_service.create_agent_workspace(
            db, user, task.id, AgentWorkspaceCreate()
        )
        storage = workspace_service.get_agent_workspace_storage(db, user, workspace.id)
        assert storage.measurement_available is False
        assert storage.usage_bytes is None
        assert storage.usage_percent is None
        assert storage.quota_enforced is True
        assert storage.limit_bytes == workspace.disk_limit_mb * 1024 * 1024
        assert calls[-1][0:2] == ("GET", f"/v1/storage/workspaces/{workspace.id}")
        assert calls[-1][3] == "secret"
        with pytest.raises(HTTPException) as error:
            workspace_service.get_agent_workspace_storage(db, other, workspace.id)
        assert error.value.status_code == 404


def test_workspace_storage_warns_at_eighty_percent(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    def fake_request(method, path, base, token, payload=None, **kwargs):
        if path == "/v1/workspaces":
            return {"id": "runner-storage", "status": "ready"}
        return {
            "workspace_id": path.rsplit("/", 1)[-1],
            "usage_bytes": 1800 * 1024 * 1024,
            "reference_count": 1,
            "measurement_available": True,
            "quota_enforced": True,
        }
    monkeypatch.setattr(workspace_service, "_runtime_request", fake_request)
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        storage = workspace_service.get_agent_workspace_storage(db, user, workspace.id)
        assert storage.usage_percent == 87.89
        assert storage.near_limit is True



def test_stale_provisioning_workspace_is_cleaned_before_idle_expiry(monkeypatch):
    from datetime import datetime, timezone
    engine = make_db()
    monkeypatch.setenv("SANDBOX_PROVISIONING_TIMEOUT_SECONDS", "60")
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    calls = []
    def fake_request(method, path, base, token, payload=None):
        calls.append((method, path))
        return {"id": "runner-pending", "status": "provisioning"} if method == "POST" else {}
    monkeypatch.setattr(workspace_service, "_runtime_request", fake_request)
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace = workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        workspace.status = "provisioning"
        workspace.expires_at = datetime.now(timezone.utc) + timedelta(hours=2)
        workspace.created_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.commit()
        assert workspace_service.cleanup_expired_agent_workspaces(db) == 1
        assert workspace.status == "expired"
        assert calls[-1] == ("DELETE", f"/v1/workspaces/by-workspace/{workspace.id}")


def test_orphan_runtime_cleanup_sends_complete_database_registry(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    calls = []
    def fake_request(method, path, base, token, payload=None, **kwargs):
        calls.append((method, path, payload, kwargs))
        if path == "/v1/workspaces":
            return {"id": "runner-registry-test", "status": "ready"}
        return {"dry_run": False, "orphan_count": 0, "orphan_workspace_ids": [], "removed_workspace_ids": [], "failures": []}
    monkeypatch.setattr(workspace_service, "_runtime_request", fake_request)
    with Session(engine) as db:
        user, task = setup_task(db)
        workspace_service.create_agent_workspace(db, user, task.id, AgentWorkspaceCreate())
        report = workspace_service.cleanup_orphaned_runtime_workspaces(db)
        assert report["orphan_count"] == 0
        assert calls[-1][0:2] == ("POST", "/v1/maintenance/orphans")
        assert calls[-1][2]["dry_run"] is False
        assert len(calls[-1][2]["referenced_workspace_ids"]) == 1
        assert calls[-1][3]["request_timeout_seconds"] == 60.0


@pytest.mark.skipif(not __import__("os").getenv("TEST_POSTGRES_URL"), reason="requires a dedicated PostgreSQL integration database")
def test_postgres_admission_serializes_concurrent_workspace_creations(monkeypatch):
    import os
    from concurrent.futures import ThreadPoolExecutor
    from app.core.config import Settings

    engine = create_engine(os.environ["TEST_POSTGRES_URL"], pool_size=5, max_overflow=5)
    Base.metadata.create_all(engine)
    monkeypatch.setattr(workspace_service, "get_settings", lambda: Settings(sandbox_max_workspaces_per_user=1, sandbox_max_workspaces_per_project=5, sandbox_max_provisioning_per_user=5, sandbox_max_provisioning_per_project=5))
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    monkeypatch.setattr(workspace_service, "_runtime_request", lambda *args, **kwargs: {"id": f"runner-{uuid4()}", "status": "provisioning"})
    with Session(engine) as db:
        user, first_task = setup_task(db)
        second_task = create_agent_task(db, user, AgentTaskCreate(project_id=first_task.project_id, max_budget_fcfa=Decimal("100"), max_iterations=5))
        user_id, task_ids = user.id, [first_task.id, second_task.id]

    def attempt(task_id):
        with Session(engine) as db:
            user_proxy = type("UserRef", (), {"id": user_id})()
            try:
                workspace_service.create_agent_workspace(db, user_proxy, task_id, AgentWorkspaceCreate())
                return "created"
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, task_ids))
    assert sorted(map(str, outcomes)) == ["429", "created"]
    with Session(engine) as db:
        assert db.query(AgentWorkspace).filter(AgentWorkspace.created_by == user_id, AgentWorkspace.status.in_(("provisioning", "ready", "stopped"))).count() == 1


def test_orphan_cleanup_refuses_empty_registry_by_default(monkeypatch):
    engine = make_db()
    monkeypatch.setattr(workspace_service, "_runtime_config", lambda: ("http://runner.internal", "secret"))
    with Session(engine) as db:
        with pytest.raises(HTTPException) as error:
            workspace_service.cleanup_orphaned_runtime_workspaces(db, dry_run=False)
        assert error.value.status_code == 409
