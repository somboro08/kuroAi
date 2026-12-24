"""Docker Engine adapter. Every workload is forced through gVisor; no runc fallback exists."""
import json
import re
import subprocess
import time
from uuid import UUID


class RuntimeUnavailable(Exception):
    pass


class RuntimeConflict(Exception):
    pass


IMAGE_DIGEST_RE = re.compile(r"^.+@sha256:[0-9a-f]{64}$")


class DockerRuntime:
    def __init__(self, images: dict[str, str], *, docker_binary: str = "docker"):
        self.images = images
        self.docker_binary = docker_binary

    def _run(self, *args: str, timeout: int = 20) -> str:
        try:
            result = subprocess.run(
                [self.docker_binary, *args],
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeUnavailable("Docker Engine is unavailable") from exc
        if result.returncode:
            message = result.stderr.strip()[:300] or "Docker Engine operation failed"
            if "Conflict" in message or "already in use" in message:
                raise RuntimeConflict("Workspace already exists")
            raise RuntimeUnavailable(message)
        return result.stdout.strip()

    def check_ready(self) -> bool:
        if set(self.images) != {"python", "node", "go"}:
            return False
        if any(not IMAGE_DIGEST_RE.fullmatch(image) for image in self.images.values()):
            return False
        try:
            runtimes = json.loads(self._run("info", "--format", "{{json .Runtimes}}"))
        except (RuntimeUnavailable, ValueError):
            return False
        return isinstance(runtimes, dict) and "runsc" in runtimes

    def create(self, workspace_id: UUID, template: str, idle_timeout_seconds: int, resources) -> str:
        if not self.check_ready():
            raise RuntimeUnavailable("gVisor runsc or immutable workspace images are not configured")
        image = self.images.get(template)
        if not image or not IMAGE_DIGEST_RE.fullmatch(image):
            raise RuntimeUnavailable("A digest-pinned image is required for this template")

        name = f"kuroai-ws-{workspace_id.hex}"
        expires_at = str(int(time.time()) + idle_timeout_seconds)
        args = [
            "create",
            "--runtime=runsc",
            "--name", name,
            "--label", "kuroai.managed=true",
            "--label", f"kuroai.workspace_id={workspace_id}",
            "--label", f"kuroai.expires_at={expires_at}",
            "--network", "none",
            "--restart=no",
            "--init",
            "--log-driver", "none",
            "--read-only",
            "--user", "10001:10001",
            "--workdir", "/workspace",
            "--cpus", str(resources.cpu),
            "--memory", f"{resources.memory_mb}m",
            "--memory-swap", f"{resources.memory_mb}m",
            "--pids-limit", "128",
            "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true",
            "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=64m,uid=10001,gid=10001,mode=0700",
            "--tmpfs", f"/workspace:rw,nosuid,nodev,size={resources.disk_mb}m,uid=10001,gid=10001,mode=0700",
            "--env", "HOME=/tmp",
            "--env", "TMPDIR=/tmp",
            "--env", "PATH=/usr/local/bin:/usr/bin:/bin",
            "--ulimit", "nofile=1024:1024",
            "--entrypoint", "/bin/sh",
            image,
            "-c", "while :; do sleep 3600; done",
        ]
        container_id = self._run(*args)
        if len(container_id) != 64 or any(ch not in "0123456789abcdef" for ch in container_id.lower()):
            raise RuntimeUnavailable("Docker Engine returned an invalid container id")
        try:
            self._run("start", container_id)
        except RuntimeUnavailable:
            try:
                self._run("rm", "-f", container_id)
            except RuntimeUnavailable:
                pass
            raise
        return container_id

    def delete(self, container_id: str) -> None:
        if len(container_id) != 64 or any(ch not in "0123456789abcdef" for ch in container_id.lower()):
            raise ValueError("Invalid runtime workspace id")
        try:
            self._run("rm", "-f", container_id)
        except RuntimeUnavailable as exc:
            # DELETE is idempotent: a workspace already removed by the TTL sweeper is gone.
            if "No such container" not in str(exc):
                raise

    def cleanup_expired(self) -> int:
        ids = self._run("ps", "-aq", "--filter", "label=kuroai.managed=true").splitlines()
        removed = 0
        for container_id in ids:
            if not container_id:
                continue
            raw = self._run("inspect", "--format", "{{json .Config.Labels}}", container_id)
            try:
                labels = json.loads(raw)
                expiry = int(labels.get("kuroai.expires_at", "0"))
            except (ValueError, TypeError, AttributeError):
                continue
            if expiry and expiry <= int(time.time()):
                self.delete(container_id)
                removed += 1
        return removed
