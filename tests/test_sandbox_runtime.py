from uuid import uuid4

from fastapi.testclient import TestClient

from runtime.api import create_app
from runtime.engine import RuntimeUnavailable


class FakeRuntime:
    def __init__(self):
        self.created = []
        self.deleted = []

    def check_ready(self):
        return True

    def create(self, workspace_id, template, idle_timeout_seconds, resources):
        self.created.append((workspace_id, template, idle_timeout_seconds, resources))
        return "a" * 64

    def delete(self, runtime_id):
        self.deleted.append(runtime_id)


def payload():
    return {
        "workspace_id": str(uuid4()),
        "template": "python",
        "idle_timeout_seconds": 1800,
        "resources": {"cpu": 1, "memory_mb": 1024, "disk_mb": 2048},
    }


def test_runtime_requires_bearer_token():
    client = TestClient(create_app(engine=FakeRuntime(), token="runtime-secret"))
    response = client.post("/v1/workspaces", json=payload())
    assert response.status_code == 401


def test_runtime_creates_workspace_only_after_authentication():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    response = client.post(
        "/v1/workspaces",
        json=payload(),
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert response.status_code == 201
    assert response.json() == {"id": "a" * 64, "status": "ready"}
    assert len(runtime.created) == 1


def test_runtime_rejects_unknown_fields_and_client_commands():
    client = TestClient(create_app(engine=FakeRuntime(), token="runtime-secret"))
    data = payload() | {"command": "id"}
    response = client.post(
        "/v1/workspaces",
        json=data,
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert response.status_code == 422


def test_runtime_rejects_unbounded_resources():
    client = TestClient(create_app(engine=FakeRuntime(), token="runtime-secret"))
    data = payload()
    data["resources"]["memory_mb"] = 999999
    response = client.post(
        "/v1/workspaces",
        json=data,
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert response.status_code == 422


def test_runtime_deletes_only_valid_container_ids():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    headers = {"Authorization": "Bearer runtime-secret"}
    bad = client.delete("/v1/workspaces/not-a-container-id", headers=headers)
    good = client.delete(f"/v1/workspaces/{'b' * 64}", headers=headers)
    assert bad.status_code == 404
    assert good.status_code == 204
    assert runtime.deleted == ["b" * 64]


def test_runtime_fails_closed_when_gvisor_is_not_ready():
    class UnreadyRuntime(FakeRuntime):
        def create(self, *args, **kwargs):
            raise RuntimeUnavailable("runsc missing")

    client = TestClient(create_app(engine=UnreadyRuntime(), token="runtime-secret"))
    response = client.post(
        "/v1/workspaces",
        json=payload(),
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert response.status_code == 503
