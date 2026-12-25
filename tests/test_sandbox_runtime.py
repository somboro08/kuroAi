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

    def delete_workspace(self, workspace_id):
        self.deleted.append(f"workspace:{workspace_id}")

    def storage_usage(self, workspace_id):
        return {"workspace_id": str(workspace_id), "volume_name": "kuroai-ws-data-test", "usage_bytes": 4096, "reference_count": 1, "measurement_available": True}

    def storage_health(self):
        return {"quota_enforced": True, "configured_driver": "quota-driver", "driver_available": True, "size_option": "size", "size_suffix": "M"}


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
    assert response.status_code == 201, response.text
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


def test_runtime_workspace_id_cleanup_is_authenticated():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    workspace_id = str(uuid4())
    assert client.delete(f"/v1/workspaces/by-workspace/{workspace_id}").status_code == 401
    response = client.delete(f"/v1/workspaces/by-workspace/{workspace_id}", headers={"Authorization": "Bearer runtime-secret"})
    assert response.status_code == 204
    assert runtime.deleted == [f"workspace:{workspace_id}"]


def test_runtime_storage_health_is_authenticated_and_reports_quota_status():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    assert client.get("/v1/storage/health").status_code == 401
    response = client.get("/v1/storage/health", headers={"Authorization": "Bearer runtime-secret"})
    assert response.status_code == 200
    assert response.json()["quota_enforced"] is True
    assert response.json()["configured_driver"] == "quota-driver"


def test_runtime_storage_usage_is_authenticated():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    workspace_id = str(uuid4())
    assert client.get(f"/v1/storage/workspaces/{workspace_id}").status_code == 401
    response = client.get(f"/v1/storage/workspaces/{workspace_id}", headers={"Authorization": "Bearer runtime-secret"})
    assert response.status_code == 200
    assert response.json()["usage_bytes"] == 4096


def test_docker_storage_usage_marks_unsupported_measurement_unknown():
    import json
    from runtime.engine import DockerRuntime
    workspace_id = uuid4()
    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: json.dumps({"Labels": {"kuroai.managed": "true", "kuroai.workspace_id": str(workspace_id)}, "UsageData": {"Size": -1, "RefCount": 1}})
    usage = runtime.storage_usage(workspace_id)
    assert usage["usage_bytes"] is None
    assert usage["measurement_available"] is False


def test_docker_workspace_cleanup_removes_orphan_volume_without_container():
    import json
    from runtime.engine import DockerRuntime
    workspace_id = uuid4()
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("volume", "inspect", "--format"):
            return json.dumps({"kuroai.managed": "true", "kuroai.workspace_id": str(workspace_id)})
        if args[:2] == ("ps", "-aq"):
            return ""
        return ""
    runtime = DockerRuntime({})
    runtime._run = fake_run
    runtime.delete_workspace(workspace_id)
    assert ("volume", "rm", f"kuroai-ws-data-{workspace_id.hex}") in calls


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
    assert response.status_code == 503, response.text


def test_docker_runtime_requires_runsc_and_digest_pinned_images(monkeypatch):
    from runtime.engine import DockerRuntime

    runtime = DockerRuntime({
        "python": "python:3.12-slim",
        "node": "node:22-slim",
        "go": "golang:1.23-alpine",
    })
    assert runtime.check_ready() is False


def test_docker_runtime_always_requests_gvisor_without_shell_interpolation(monkeypatch):
    import json
    import subprocess
    from types import SimpleNamespace
    from runtime.engine import DockerRuntime
    from runtime.schemas import WorkspaceResources
    calls = []
    workspace_id = uuid4()
    volume_name = f"kuroai-ws-data-{workspace_id.hex}"
    volume = {"Driver": "quota-driver", "Options": {"size": "512M"}, "Labels": {"kuroai.managed": "true", "kuroai.workspace_id": str(workspace_id)}}
    def fake_run(args, **kwargs):
        calls.append((args, kwargs))
        if args[1:3] == ["info", "--format"]:
            return SimpleNamespace(returncode=0, stdout=json.dumps({"Runtimes": {"runsc": {"path": "runsc"}}, "Plugins": {"Volume": ["quota-driver"]}}), stderr="")
        if args[1:3] in (["volume", "inspect"], ["volume", "create"]):
            if args[2] == "inspect" and not any(call_args[0][1:3] == ["volume", "create"] for call_args in calls):
                return SimpleNamespace(returncode=1, stdout="", stderr="Error: No such volume")
            return SimpleNamespace(returncode=0, stdout=json.dumps(volume) if args[2] == "inspect" else volume_name, stderr="")
        if args[1] == "create":
            return SimpleNamespace(returncode=0, stdout="c" * 64, stderr="")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(subprocess, "run", fake_run)
    runtime = DockerRuntime({"python": "registry.example/python@sha256:" + "a" * 64, "node": "registry.example/node@sha256:" + "b" * 64, "go": "registry.example/go@sha256:" + "c" * 64}, volume_driver="quota-driver", volume_quota_enforced=True)
    container_id = runtime.create(workspace_id, "python", 900, WorkspaceResources(cpu=1, memory_mb=512, disk_mb=512))
    create_args = next(args for args, _ in calls if len(args) > 1 and args[1] == "create" and args[0] == "docker")
    volume_args = next(args for args, _ in calls if len(args) > 2 and args[1:3] == ["volume", "create"])
    assert volume_args[volume_args.index("--driver") + 1] == "quota-driver"
    assert volume_args[volume_args.index("--opt") + 1] == "size=512M"
    assert container_id == "c" * 64
    assert "--runtime=runsc" in create_args
    assert "--network" in create_args and create_args[create_args.index("--network") + 1] == "none"
    assert "--read-only" in create_args
    assert "--cap-drop" in create_args and "ALL" in create_args
    assert "--pids-limit" in create_args and "--memory-swap" in create_args
    assert "--publish" not in create_args and "-p" not in create_args
    assert create_args[create_args.index("--mount") + 1] == f"type=volume,source={volume_name},target=/workspace"
    assert kwargs_not_shell(calls)


def kwargs_not_shell(calls):
    return all(call_kwargs.get("shell") is not True for _, call_kwargs in calls)


def test_docker_runtime_readiness_fails_closed_without_quota_driver():
    from runtime.engine import DockerRuntime
    images = {"python": "registry.example/python@sha256:" + "a" * 64, "node": "registry.example/node@sha256:" + "b" * 64, "go": "registry.example/go@sha256:" + "c" * 64}
    assert not DockerRuntime(images, volume_driver="local", volume_quota_enforced=True).check_ready()


def test_docker_runtime_readiness_requires_loaded_quota_driver(monkeypatch):
    import json
    import subprocess
    from types import SimpleNamespace
    from runtime.engine import DockerRuntime
    info = {"Runtimes": {"runsc": {"path": "runsc"}}, "Plugins": {"Volume": ["local", "quota-driver"]}}
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=json.dumps(info), stderr=""))
    images = {"python": "registry.example/python@sha256:" + "a" * 64, "node": "registry.example/node@sha256:" + "b" * 64, "go": "registry.example/go@sha256:" + "c" * 64}
    assert DockerRuntime(images, volume_driver="quota-driver", volume_quota_enforced=True).check_ready()
    assert not DockerRuntime(images, volume_driver="missing-driver", volume_quota_enforced=True).check_ready()
    assert not DockerRuntime(images, volume_driver="quota-driver", volume_quota_enforced=False).check_ready()


def test_workspace_volume_is_created_with_requested_quota_option():
    import json
    from runtime.engine import DockerRuntime
    workspace_id = uuid4()
    volume_name = f"kuroai-ws-data-{workspace_id.hex}"
    volume = {"Driver": "quota-driver", "Options": {"size": "512M"}, "Labels": {"kuroai.managed": "true", "kuroai.workspace_id": str(workspace_id)}}
    calls = []
    runtime = DockerRuntime({}, volume_driver="quota-driver", volume_quota_enforced=True)
    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[:3] == ("volume", "inspect", "--format"):
            if not any(call[:2] == ("volume", "create") for call in calls):
                raise RuntimeUnavailable("No such volume")
            return json.dumps(volume)
        if args[:2] == ("volume", "create"):
            return volume_name
        if args[:2] == ("info", "--format"):
            return json.dumps({"Plugins": {"Volume": ["quota-driver"]}})
        raise AssertionError(args)
    runtime._run = fake_run
    runtime._ensure_workspace_volume(volume_name, workspace_id, 512)
    create = next(call for call in calls if call[:2] == ("volume", "create"))
    assert create[create.index("--driver") + 1] == "quota-driver"
    assert create[create.index("--opt") + 1] == "size=512M"


def test_docker_runtime_requires_valid_sha256_image_digests():
    from runtime.engine import DockerRuntime

    runtime = DockerRuntime({
        "python": "registry.example/python@sha256:" + "a" * 64,
        "node": "registry.example/node@sha256:invalid",
        "go": "registry.example/go@sha256:" + "c" * 64,
    })
    assert runtime.check_ready() is False


def test_docker_runtime_refuses_to_fallback_when_runsc_is_missing(monkeypatch):
    import subprocess
    from types import SimpleNamespace

    from runtime.engine import DockerRuntime

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout='{"runc":{"path":"runc"}}', stderr=""),
    )
    runtime = DockerRuntime({
        "python": "registry.example/python@sha256:" + "a" * 64,
        "node": "registry.example/node@sha256:" + "b" * 64,
        "go": "registry.example/go@sha256:" + "c" * 64,
    })
    assert runtime.check_ready() is False


def test_runtime_executes_command_only_after_authentication():
    class ExecRuntime(FakeRuntime):
        def __init__(self):
            super().__init__()
            self.exec_calls = []

        def exec_command(self, runtime_id, argv, **kwargs):
            self.exec_calls.append((runtime_id, argv, kwargs))
            return {
                "exit_code": 0,
                "stdout": "hello",
                "stderr": "",
                "duration_ms": 4,
                "timed_out": False,
                "output_limited": False,
            }

    runtime = ExecRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    workspace_id = "d" * 64
    body = {"argv": ["python", "-c", "print('hello')"], "cwd": "/workspace", "timeout_seconds": 10}
    denied = client.post(f"/v1/workspaces/{workspace_id}/exec", json=body)
    allowed = client.post(
        f"/v1/workspaces/{workspace_id}/exec",
        json=body,
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert denied.status_code == 401
    assert allowed.status_code == 200
    assert allowed.json()["stdout"] == "hello"
    assert runtime.exec_calls[0][1] == body["argv"]


def test_runtime_exec_rejects_path_traversal_and_extra_fields():
    runtime = FakeRuntime()
    runtime.exec_command = lambda *args, **kwargs: {}
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    headers = {"Authorization": "Bearer runtime-secret"}
    url = f"/v1/workspaces/{'d' * 64}/exec"
    traversal = client.post(url, json={"argv": ["pwd"], "cwd": "/workspace/../etc"}, headers=headers)
    extra = client.post(url, json={"argv": ["pwd"], "command": "id"}, headers=headers)
    assert traversal.status_code == 422
    prefix_escape = client.post(url, json={"argv": ["pwd"], "cwd": "/workspace-escape"}, headers=headers)
    assert prefix_escape.status_code == 422
    assert extra.status_code == 422


def test_runtime_exec_rejects_invalid_workspace_id():
    runtime = FakeRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    response = client.post(
        "/v1/workspaces/not-valid/exec",
        json={"argv": ["id"]},
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert response.status_code == 404


def test_docker_exec_uses_argv_without_host_shell_and_caps_output(monkeypatch):
    import subprocess
    import sys

    from runtime.engine import DockerRuntime

    real_popen = subprocess.Popen
    observed = []

    def fake_popen(command, **kwargs):
        observed.append(command)
        return real_popen(
            [sys.executable, "-c", "print('ok')"],
            **kwargs,
        )

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: "true"
    result = runtime.exec_command(
        "e" * 64,
        ["python", "-c", "print('not run on host')"],
        timeout_seconds=5,
    )
    assert result["exit_code"] == 0
    assert result["stdout"].strip() == "ok"
    assert observed[0][:4] == ["docker", "exec", "-i", "--workdir"]
    assert "timeout" in observed[0] and "-k" in observed[0]
    assert observed[0][-3:] == ["python", "-c", "print('not run on host')"]


def test_docker_exec_enforces_timeout(monkeypatch):
    import subprocess
    import sys

    from runtime.engine import DockerRuntime

    real_popen = subprocess.Popen

    def fake_popen(command, **kwargs):
        return real_popen([sys.executable, "-c", "import time; time.sleep(5)"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: "true"
    result = runtime.exec_command(
        "e" * 64,
        ["sleep", "5"],
        timeout_seconds=1,
    )
    assert result["timed_out"] is True


def test_docker_exec_enforces_output_limit(monkeypatch):
    import subprocess
    import sys

    from runtime.engine import DockerRuntime

    real_popen = subprocess.Popen

    def fake_popen(command, **kwargs):
        return real_popen([sys.executable, "-c", "print('x' * 5000)"], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: "true"
    result = runtime.exec_command(
        "e" * 64,
        ["python", "-c", "print('x')"],
        timeout_seconds=5,
        max_output_bytes=1024,
    )
    assert result["output_limited"] is True
    assert len(result["stdout"].encode()) + len(result["stderr"].encode()) <= 1024


def test_runtime_file_transfer_is_authenticated_and_binary_safe():
    import base64

    class FileRuntime(FakeRuntime):
        def __init__(self):
            super().__init__()
            self.writes = []

        def write_file(self, runtime_id, path, content_base64):
            raw = base64.b64decode(content_base64)
            self.writes.append((runtime_id, path, raw))
            return {"path": path, "size_bytes": len(raw)}

        def read_file(self, runtime_id, path):
            raw = b"hello\\x00world"
            return {
                "path": path,
                "content_base64": base64.b64encode(raw).decode("ascii"),
                "size_bytes": len(raw),
            }

    runtime = FileRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    url = f"/v1/workspaces/{'f' * 64}"
    data = b"source\\x00code"
    encoded = base64.b64encode(data).decode("ascii")
    denied = client.post(f"{url}/files/write", json={"path": "src/main.bin", "content_base64": encoded})
    written = client.post(
        f"{url}/files/write",
        json={"path": "src/main.bin", "content_base64": encoded},
        headers={"Authorization": "Bearer runtime-secret"},
    )
    read = client.post(
        f"{url}/files/read",
        json={"path": "src/main.bin"},
        headers={"Authorization": "Bearer runtime-secret"},
    )
    assert denied.status_code == 401
    assert written.status_code == 200
    assert runtime.writes[0][2] == data
    assert read.status_code == 200
    assert base64.b64decode(read.json()["content_base64"]) == b"hello\\x00world"


def test_runtime_file_transfer_rejects_traversal_and_invalid_base64():
    runtime = FakeRuntime()
    runtime.write_file = lambda *args: {}
    runtime.read_file = lambda *args: {}
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    headers = {"Authorization": "Bearer runtime-secret"}
    url = f"/v1/workspaces/{'f' * 64}"
    traversal = client.post(
        f"{url}/files/write",
        json={"path": "../outside.txt", "content_base64": "aGk="},
        headers=headers,
    )
    invalid = client.post(
        f"{url}/files/write",
        json={"path": "file.txt", "content_base64": "%%%"},
        headers=headers,
    )
    assert traversal.status_code == 422
    assert invalid.status_code == 422


def test_docker_runtime_does_not_delete_unmanaged_containers():
    from runtime.engine import DockerRuntime

    runtime = DockerRuntime({})
    calls = []

    def fake_run(*args, **kwargs):
        calls.append(args)
        return "false" if args[0] == "inspect" else ""

    runtime._run = fake_run
    runtime.delete("a" * 64)
    assert len(calls) == 1
    assert calls[0][0] == "inspect"


def test_docker_runtime_only_executes_inside_managed_containers(monkeypatch):
    import subprocess
    import sys

    from runtime.engine import DockerRuntime, RuntimeNotFound

    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: "false"
    try:
        runtime.exec_command("a" * 64, ["id"])
    except RuntimeNotFound:
        pass
    else:
        raise AssertionError("Unmanaged containers must not receive commands")


def test_runtime_stop_and_start_keep_workspace_volume():
    class LifecycleRuntime(FakeRuntime):
        def __init__(self):
            super().__init__()
            self.stopped = []
            self.started = []
        def stop(self, runtime_id):
            self.stopped.append(runtime_id)
        def start(self, runtime_id):
            self.started.append(runtime_id)
    runtime = LifecycleRuntime()
    client = TestClient(create_app(engine=runtime, token="runtime-secret"))
    headers = {"Authorization": "Bearer runtime-secret"}
    runtime_id = "a" * 64
    stopped = client.post(f"/v1/workspaces/{runtime_id}/stop", headers=headers)
    started = client.post(f"/v1/workspaces/{runtime_id}/start", headers=headers)
    assert stopped.status_code == 204 and started.status_code == 204
    assert runtime.stopped == [runtime_id] and runtime.started == [runtime_id]


def test_runtime_host_storage_health_is_authenticated():
    class HostMetricsRuntime(FakeRuntime):
        def host_storage_health(self):
            return {"measurement_available": True, "free_bytes": 100, "free_percent": 10, "low_disk": True}
    client = TestClient(create_app(engine=HostMetricsRuntime(), token="runtime-secret"))
    assert client.get("/v1/host/storage/health").status_code == 401
    response = client.get("/v1/host/storage/health", headers={"Authorization": "Bearer runtime-secret"})
    assert response.status_code == 200
    assert response.json()["low_disk"] is True


def test_runtime_orphan_cleanup_is_authenticated_and_defaults_to_dry_run():
    class OrphanRuntime(FakeRuntime):
        def cleanup_orphaned_workspaces(self, referenced_workspace_ids, *, dry_run=True):
            return {"dry_run": dry_run, "orphan_count": 1, "orphan_workspace_ids": [str(uuid4())], "removed_workspace_ids": [], "failures": []}
    client = TestClient(create_app(engine=OrphanRuntime(), token="runtime-secret"))
    body = {"referenced_workspace_ids": []}
    assert client.post("/v1/maintenance/orphans", json=body).status_code == 401
    response = client.post("/v1/maintenance/orphans", json=body, headers={"Authorization": "Bearer runtime-secret"})
    assert response.status_code == 200
    assert response.json()["dry_run"] is True


def test_docker_runtime_host_storage_health_reports_low_disk(monkeypatch):
    import json
    from types import SimpleNamespace
    from runtime.engine import DockerRuntime
    monkeypatch.setattr("runtime.engine.shutil.disk_usage", lambda path: SimpleNamespace(total=1000, used=920, free=80))
    runtime = DockerRuntime({})
    runtime._run = lambda *args, **kwargs: json.dumps({"DockerRootDir": "/var/lib/docker"})
    health = runtime.host_storage_health()
    assert health["measurement_available"] is True
    assert health["free_bytes"] == 80
    assert health["low_disk"] is True


def test_docker_runtime_orphan_cleanup_dry_run_and_removes_only_unreferenced_ids():
    import json
    from runtime.engine import DockerRuntime
    orphan_id = uuid4()
    referenced_id = uuid4()
    calls = []
    def fake_run(*args, **kwargs):
        calls.append(args)
        if args[:4] == ("volume", "ls", "-q", "--filter"):
            return "orphan-volume"
        if args[:3] == ("volume", "inspect", "--format"):
            return json.dumps({"kuroai.managed": "true", "kuroai.workspace_id": str(orphan_id)})
        if args[:2] == ("ps", "-aq"):
            return ""
        if args[:2] == ("volume", "rm"):
            return ""
        raise AssertionError(args)
    runtime = DockerRuntime({})
    runtime._run = fake_run
    dry = runtime.cleanup_orphaned_workspaces({referenced_id}, dry_run=True)
    assert dry["orphan_count"] == 1
    assert dry["removed_workspace_ids"] == []
    calls.clear()
    removed = runtime.cleanup_orphaned_workspaces({referenced_id}, dry_run=False)
    assert removed["removed_workspace_ids"] == [str(orphan_id)]
    assert ("volume", "rm", f"kuroai-ws-data-{orphan_id.hex}") in calls
