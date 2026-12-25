"""Docker Engine adapter. Every workload is forced through gVisor; no runc fallback exists."""
import json
import os
import re
import selectors
import subprocess
import time
import shutil
from uuid import UUID


class RuntimeUnavailable(Exception):
    pass


class RuntimeConflict(Exception):
    pass


class RuntimeNotFound(Exception):
    pass


class RuntimeExecutionError(Exception):
    pass


IMAGE_DIGEST_RE = re.compile(r"^.+@sha256:[0-9a-f]{64}$")
CONTAINER_ID_RE = re.compile(r"^[0-9a-f]{64}$")
MAX_COMMAND_OUTPUT_BYTES = 256 * 1024
MAX_COMMAND_STDIN_BYTES = 256 * 1024


class DockerRuntime:
    def __init__(self, images: dict[str, str], *, docker_binary: str = "docker", volume_driver: str | None = None, volume_size_option: str | None = None, volume_size_suffix: str | None = None, volume_quota_enforced: bool | None = None):
        self.images = images
        self.docker_binary = docker_binary
        self.volume_driver = (volume_driver if volume_driver is not None else os.getenv("RUNTIME_VOLUME_DRIVER", "")).strip()
        self.volume_size_option = volume_size_option or os.getenv("RUNTIME_VOLUME_SIZE_OPTION", "size")
        self.volume_size_suffix = volume_size_suffix or os.getenv("RUNTIME_VOLUME_SIZE_SUFFIX", "M")
        if volume_quota_enforced is None:
            volume_quota_enforced = os.getenv("RUNTIME_VOLUME_QUOTA_ENFORCED", "false").lower() == "true"
        self.volume_quota_enforced = volume_quota_enforced

    def _storage_configuration_valid(self) -> bool:
        return bool(self.volume_driver and self.volume_driver != "local" and re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", self.volume_size_option) and self.volume_size_suffix in {"M", "G"} and self.volume_quota_enforced)

    def storage_health(self) -> dict:
        plugin_available = False
        if self._storage_configuration_valid():
            try:
                info = json.loads(self._run("info", "--format", "{{json .}}"))
                plugin_available = self.volume_driver in ((info.get("Plugins") or {}).get("Volume") or [])
            except (RuntimeUnavailable, ValueError, AttributeError):
                plugin_available = False
        return {"quota_enforced": bool(self._storage_configuration_valid() and plugin_available), "configured_driver": self.volume_driver or None, "driver_available": plugin_available, "size_option": self.volume_size_option, "size_suffix": self.volume_size_suffix}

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
        if not self._storage_configuration_valid():
            return False
        try:
            info = json.loads(self._run("info", "--format", "{{json .}}"))
        except (RuntimeUnavailable, ValueError):
            return False
        runtimes = info.get("Runtimes") or {}
        volume_plugins = (info.get("Plugins") or {}).get("Volume") or []
        return isinstance(runtimes, dict) and "runsc" in runtimes and isinstance(volume_plugins, list) and self.volume_driver in volume_plugins

    def create(self, workspace_id: UUID, template: str, idle_timeout_seconds: int, resources) -> str:
        if not self.check_ready():
            raise RuntimeUnavailable("gVisor runsc or immutable workspace images are not configured")
        image = self.images.get(template)
        if not image or not IMAGE_DIGEST_RE.fullmatch(image):
            raise RuntimeUnavailable("A digest-pinned image is required for this template")

        name = f"kuroai-ws-{workspace_id.hex}"
        volume_name = f"kuroai-ws-data-{workspace_id.hex}"
        self._ensure_workspace_volume(volume_name, workspace_id, resources.disk_mb)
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
            "--mount", f"type=volume,source={volume_name},target=/workspace",
            "--env", "HOME=/tmp",
            "--env", "TMPDIR=/tmp",
            "--env", "PATH=/usr/local/bin:/usr/bin:/bin",
            "--ulimit", "nofile=1024:1024",
            "--entrypoint", "/bin/sh",
            image,
            "-c", "while :; do sleep 3600; done",
        ]
        container_id = self._run(*args)
        if not CONTAINER_ID_RE.fullmatch(container_id):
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

    def _ensure_workspace_volume(self, volume_name: str, workspace_id: UUID, disk_mb: int) -> None:
        if not self.storage_health()["quota_enforced"]:
            raise RuntimeUnavailable("A quota-enforcing workspace volume driver is required")
        expected_size = f"{disk_mb}{self.volume_size_suffix}"
        try:
            raw = self._run("volume", "inspect", "--format", "{{json .}}", volume_name)
        except RuntimeUnavailable as exc:
            if "No such volume" not in str(exc):
                raise
            self._run("volume", "create", "--driver", self.volume_driver, "--opt", f"{self.volume_size_option}={expected_size}", "--label", "kuroai.managed=true", "--label", f"kuroai.workspace_id={workspace_id}", volume_name)
            raw = self._run("volume", "inspect", "--format", "{{json .}}", volume_name)
        try:
            volume = json.loads(raw)
            labels, options, driver = volume.get("Labels") or {}, volume.get("Options") or {}, volume.get("Driver")
        except (ValueError, TypeError, AttributeError) as exc:
            raise RuntimeUnavailable("Docker returned invalid workspace volume metadata") from exc
        if labels.get("kuroai.managed") != "true" or labels.get("kuroai.workspace_id") != str(workspace_id):
            raise RuntimeConflict("Workspace storage volume is not managed by KuroAI")
        if driver != self.volume_driver or options.get(self.volume_size_option) != expected_size:
            raise RuntimeConflict("Workspace volume does not have the required quota configuration")

    def _workspace_volume_for_container(self, container_id: str) -> str:
        workspace_id = self._run("inspect", "--format", '{{ index .Config.Labels "kuroai.workspace_id" }}', container_id)
        try:
            parsed = UUID(workspace_id)
        except (ValueError, TypeError, AttributeError) as exc:
            raise RuntimeNotFound("Workspace not found") from exc
        volume_name = f"kuroai-ws-data-{parsed.hex}"
        self._ensure_existing_managed_volume(volume_name, parsed)
        return volume_name

    def _ensure_existing_managed_volume(self, volume_name: str, workspace_id: UUID) -> None:
        try:
            managed = self._run("volume", "inspect", "--format", '{{ index .Labels "kuroai.managed" }}', volume_name)
            owner = self._run("volume", "inspect", "--format", '{{ index .Labels "kuroai.workspace_id" }}', volume_name)
        except RuntimeUnavailable as exc:
            if "No such volume" in str(exc):
                return
            raise
        if managed != "true" or owner != str(workspace_id):
            raise RuntimeNotFound("Workspace not found")

    def _assert_managed_workspace(self, container_id: str) -> None:
        if not CONTAINER_ID_RE.fullmatch(container_id):
            raise RuntimeNotFound("Workspace not found")
        try:
            label = self._run(
                "inspect",
                "--format",
                '{{ index .Config.Labels "kuroai.managed" }}',
                container_id,
            )
        except RuntimeUnavailable as exc:
            if "No such object" in str(exc) or "No such container" in str(exc):
                raise RuntimeNotFound("Workspace not found") from exc
            raise
        if label != "true":
            raise RuntimeNotFound("Workspace not found")

    def exec_command(
        self,
        container_id: str,
        argv: list[str],
        *,
        cwd: str = "/workspace",
        stdin: str = "",
        timeout_seconds: int = 30,
        max_output_bytes: int = MAX_COMMAND_OUTPUT_BYTES,
    ) -> dict:
        self._assert_managed_workspace(container_id)
        if not argv or len(argv) > 128 or any(not isinstance(arg, str) or len(arg) > 4096 or "\x00" in arg for arg in argv):
            raise ValueError("Invalid command arguments")
        if (cwd != "/workspace" and not cwd.startswith("/workspace/")) or "\x00" in cwd or any(part == ".." for part in cwd.split("/")):
            raise ValueError("Working directory must stay inside /workspace")
        input_bytes = stdin.encode("utf-8")
        if len(input_bytes) > MAX_COMMAND_STDIN_BYTES:
            raise ValueError("Command input exceeds the limit")
        if not 1 <= timeout_seconds <= 120 or not 1024 <= max_output_bytes <= MAX_COMMAND_OUTPUT_BYTES:
            raise ValueError("Command limits are outside the allowed range")

        command = [self.docker_binary, "exec", "-i", "--workdir", cwd, container_id, "timeout", "-s", "KILL", "-k", "1s", f"{timeout_seconds}s", *argv]
        started = time.monotonic()
        try:
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
            )
        except OSError as exc:
            raise RuntimeUnavailable("Could not start isolated workspace command") from exc

        selector = selectors.DefaultSelector()
        stdout = bytearray()
        stderr = bytearray()
        input_offset = 0
        output_limited = False
        timed_out = False
        streams = {
            process.stdout: (selectors.EVENT_READ, stdout),
            process.stderr: (selectors.EVENT_READ, stderr),
        }
        try:
            for stream, (event, _) in streams.items():
                os.set_blocking(stream.fileno(), False)
                selector.register(stream, event, data=(event, streams[stream][1]))
            os.set_blocking(process.stdin.fileno(), False)
            if input_bytes:
                selector.register(process.stdin, selectors.EVENT_WRITE)
            else:
                process.stdin.close()

            while selector.get_map():
                remaining = timeout_seconds + 3 - (time.monotonic() - started)
                if remaining <= 0:
                    timed_out = True
                    process.kill()
                    break
                events = selector.select(min(remaining, 0.1))
                if process.poll() is not None and not events:
                    # Drain any buffered output before leaving the loop.
                    for key in list(selector.get_map().values()):
                        if key.fileobj is process.stdin:
                            selector.unregister(key.fileobj)
                            key.fileobj.close()
                    if not any(key.data[0] == selectors.EVENT_READ for key in selector.get_map().values()):
                        break
                for key, _ in events:
                    stream = key.fileobj
                    if stream is process.stdin:
                        try:
                            written = os.write(stream.fileno(), input_bytes[input_offset:input_offset + 8192])
                            input_offset += written
                        except BrokenPipeError:
                            input_offset = len(input_bytes)
                        if input_offset >= len(input_bytes):
                            selector.unregister(stream)
                            stream.close()
                        continue
                    target = key.data[1]
                    remaining_output = max_output_bytes - len(stdout) - len(stderr)
                    try:
                        chunk = os.read(stream.fileno(), min(65536, max(1, remaining_output + 1)))
                    except BlockingIOError:
                        continue
                    if not chunk:
                        selector.unregister(stream)
                        stream.close()
                        continue
                    accepted = chunk[:max(0, remaining_output)]
                    target.extend(accepted)
                    if len(accepted) < len(chunk):
                        output_limited = True
                        process.kill()
                        break
                if output_limited:
                    break
            if timed_out or output_limited:
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            else:
                remaining = max(0.1, timeout_seconds + 3 - (time.monotonic() - started))
                try:
                    process.wait(timeout=remaining)
                except subprocess.TimeoutExpired:
                    timed_out = True
                    process.kill()
                    process.wait()
        finally:
            selector.close()
            for stream in (process.stdin, process.stdout, process.stderr):
                if stream and not stream.closed:
                    stream.close()

        return {
            "exit_code": process.returncode if process.returncode is not None else -1,
            "stdout": stdout.decode("utf-8", errors="replace"),
            "stderr": stderr.decode("utf-8", errors="replace"),
            "duration_ms": int((time.monotonic() - started) * 1000),
            "timed_out": timed_out,
            "output_limited": output_limited,
        }


    @staticmethod
    def _validate_workspace_file_path(path: str) -> str:
        from pathlib import PurePosixPath

        if not path or chr(0) in path or "\\\\" in path:
            raise ValueError("Invalid workspace file path")
        candidate = PurePosixPath(path)
        if candidate.is_absolute() or any(part in {"", ".", ".."} for part in candidate.parts):
            raise ValueError("File path must be relative to /workspace")
        normalized = candidate.as_posix()
        if normalized in {"", "."}:
            raise ValueError("A file path is required")
        return normalized

    def write_file(self, container_id: str, path: str, content_base64: str) -> dict:
        import base64

        safe_path = self._validate_workspace_file_path(path)
        try:
            raw = base64.b64decode(content_base64, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("File content must be valid base64") from exc
        if not raw or len(raw) > 180 * 1024:
            raise ValueError("File content must be between 1 byte and 180 KiB")
        encoded = base64.b64encode(raw).decode("ascii")
        result = self.exec_command(
            container_id,
            ["/bin/sh", "-c", 'base64 -d > "$1"', "kuroai-file-write", f"/workspace/{safe_path}"],
            cwd="/workspace",
            stdin=encoded,
            timeout_seconds=30,
            max_output_bytes=1024,
        )
        if result["exit_code"] != 0 or result["timed_out"]:
            raise RuntimeExecutionError("Workspace file could not be written")
        return {"path": safe_path, "size_bytes": len(raw)}

    def read_file(self, container_id: str, path: str) -> dict:
        import base64

        safe_path = self._validate_workspace_file_path(path)
        result = self.exec_command(
            container_id,
            ["/bin/sh", "-c", 'base64 "$1"', "kuroai-file-read", f"/workspace/{safe_path}"],
            cwd="/workspace",
            timeout_seconds=30,
            max_output_bytes=MAX_COMMAND_OUTPUT_BYTES,
        )
        if result["exit_code"] != 0 or result["timed_out"] or result["output_limited"]:
            raise RuntimeExecutionError("Workspace file could not be read or exceeds the transfer limit")
        encoded = result["stdout"].strip()
        try:
            raw = base64.b64decode(encoded, validate=False)
        except (ValueError, TypeError) as exc:
            raise RuntimeExecutionError("Workspace returned invalid file data") from exc
        if len(raw) > 180 * 1024:
            raise RuntimeExecutionError("Workspace file exceeds the transfer limit")
        return {"path": safe_path, "content_base64": base64.b64encode(raw).decode("ascii"), "size_bytes": len(raw)}

    def delete_workspace(self, workspace_id: UUID) -> None:
        """Remove managed containers and storage even when provisioning left no container."""
        volume_name = f"kuroai-ws-data-{workspace_id.hex}"
        volume_exists = True
        try:
            labels_raw = self._run("volume", "inspect", "--format", "{{json .Labels}}", volume_name)
        except RuntimeUnavailable as exc:
            if "No such volume" in str(exc):
                volume_exists = False
            else:
                raise
        if volume_exists:
            try:
                labels = json.loads(labels_raw)
            except (ValueError, TypeError) as exc:
                raise RuntimeNotFound("Workspace storage not found") from exc
            if labels.get("kuroai.managed") != "true" or labels.get("kuroai.workspace_id") != str(workspace_id):
                raise RuntimeNotFound("Workspace storage not found")
        container_ids = self._run("ps", "-aq", "--filter", "label=kuroai.managed=true", "--filter", f"label=kuroai.workspace_id={workspace_id}").splitlines()
        for container_id in filter(None, container_ids):
            if not CONTAINER_ID_RE.fullmatch(container_id):
                raise RuntimeUnavailable("Docker returned an invalid workspace container id")
            raw = self._run("inspect", "--format", "{{json .Config.Labels}}", container_id)
            try:
                container_labels = json.loads(raw)
            except (ValueError, TypeError) as exc:
                raise RuntimeNotFound("Workspace container not found") from exc
            if container_labels.get("kuroai.managed") != "true" or container_labels.get("kuroai.workspace_id") != str(workspace_id):
                raise RuntimeNotFound("Workspace container not found")
            self._run("rm", "-f", container_id)
        if volume_exists:
            try:
                self._run("volume", "rm", volume_name)
            except RuntimeUnavailable as exc:
                if "No such volume" not in str(exc):
                    raise

    def host_storage_health(self) -> dict:
        """Measure free space on the Docker data-root filesystem when locally visible."""
        try:
            info = json.loads(self._run("info", "--format", "{{json .}}"))
            root = info.get("DockerRootDir")
            if not isinstance(root, str) or not root:
                raise ValueError("DockerRootDir is unavailable")
            usage = shutil.disk_usage(root)
        except (RuntimeUnavailable, ValueError, OSError, TypeError):
            return {"measurement_available": False, "docker_root_dir": None, "total_bytes": None, "free_bytes": None, "free_percent": None, "low_disk": None, "warning_free_percent": None}
        free_percent = round((usage.free / usage.total) * 100, 2) if usage.total else None
        try:
            warning = float(os.getenv("RUNTIME_HOST_DISK_WARNING_FREE_PERCENT", "15"))
        except ValueError:
            warning = 15.0
        warning = min(50.0, max(1.0, warning))
        return {"measurement_available": True, "docker_root_dir": root, "total_bytes": usage.total, "free_bytes": usage.free, "free_percent": free_percent, "low_disk": free_percent is not None and free_percent <= warning, "warning_free_percent": warning}

    def cleanup_orphaned_workspaces(self, referenced_workspace_ids: set[UUID], *, dry_run: bool = True) -> dict:
        """Find KuroAI-labelled storage/containers absent from the control-plane registry."""
        candidates: set[UUID] = set()
        for kind, args in (
            ("volume", ("volume", "ls", "-q", "--filter", "label=kuroai.managed=true")),
            ("container", ("ps", "-aq", "--filter", "label=kuroai.managed=true")),
        ):
            identifiers = self._run(*args).splitlines()
            for identifier in filter(None, identifiers):
                if kind == "volume":
                    raw = self._run("volume", "inspect", "--format", "{{json .Labels}}", identifier)
                else:
                    if not CONTAINER_ID_RE.fullmatch(identifier):
                        continue
                    raw = self._run("inspect", "--format", '{{json .Config.Labels}}', identifier)
                try:
                    labels = json.loads(raw)
                    workspace_id = UUID(labels.get("kuroai.workspace_id", ""))
                except (ValueError, TypeError, AttributeError):
                    continue
                if labels.get("kuroai.managed") == "true" and workspace_id not in referenced_workspace_ids:
                    candidates.add(workspace_id)
        removed, failures = [], []
        for workspace_id in sorted(candidates, key=str):
            if dry_run:
                continue
            try:
                self.delete_workspace(workspace_id)
                removed.append(str(workspace_id))
            except (RuntimeUnavailable, RuntimeNotFound) as exc:
                failures.append({"workspace_id": str(workspace_id), "reason": str(exc)[:200]})
        return {"dry_run": dry_run, "orphan_count": len(candidates), "orphan_workspace_ids": sorted(map(str, candidates)), "removed_workspace_ids": removed, "failures": failures}

    def delete(self, container_id: str) -> None:
        try:
            self._assert_managed_workspace(container_id)
        except RuntimeNotFound:
            return
        raw = self._run("inspect", "--format", '{{ index .Config.Labels "kuroai.workspace_id" }}', container_id)
        try:
            workspace_id = UUID(raw)
        except (ValueError, TypeError, AttributeError) as exc:
            raise RuntimeNotFound("Workspace not found") from exc
        self.delete_workspace(workspace_id)

    def storage_usage(self, workspace_id: UUID) -> dict:
        """Return Docker-reported usage; None means the driver has no measurement."""
        volume_name = f"kuroai-ws-data-{workspace_id.hex}"
        try:
            raw = self._run("volume", "inspect", "--format", "{{json .}}", volume_name)
        except RuntimeUnavailable as exc:
            if "No such volume" in str(exc):
                raise RuntimeNotFound("Workspace storage not found") from exc
            raise
        try:
            volume = json.loads(raw)
            labels = volume.get("Labels") or {}
            usage = volume.get("UsageData") or {}
            size, refs = usage.get("Size"), usage.get("RefCount")
        except (ValueError, TypeError, AttributeError) as exc:
            raise RuntimeUnavailable("Docker returned invalid volume metadata") from exc
        if labels.get("kuroai.managed") != "true" or labels.get("kuroai.workspace_id") != str(workspace_id):
            raise RuntimeNotFound("Workspace storage not found")
        available = isinstance(size, int) and size >= 0
        storage_health = self.storage_health()
        return {
            "workspace_id": str(workspace_id),
            "volume_name": volume_name,
            "usage_bytes": size if available else None,
            "reference_count": refs if isinstance(refs, int) and refs >= 0 else None,
            "measurement_available": available,
            "quota_enforced": storage_health["quota_enforced"] and volume.get("Driver") == self.volume_driver and (volume.get("Options") or {}).get(self.volume_size_option) is not None,
        }

    def stop(self, container_id: str) -> None:
        self._assert_managed_workspace(container_id)
        self._run("stop", "--time", "10", container_id)

    def start(self, container_id: str) -> None:
        self._assert_managed_workspace(container_id)
        self._run("start", container_id)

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
