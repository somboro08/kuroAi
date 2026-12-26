# KuroAI dedicated Linux runtime worker — validation checklist

This runbook is a deployment gate, not a claim that runtime isolation has been proven. Do not use a shared host or enable untrusted multi-tenant workloads until every required check passes.

## 0. Host boundary

- Dedicated disposable Linux VM/worker; no production workloads, credentials, or sensitive host mounts.
- Docker Engine installed; gVisor `runsc` registered as a Docker runtime.
- A quota-capable volume driver installed and configured. Docker's generic `local` driver is not acceptable.
- No public listener for runtime port 8081. Docker socket access is host-administrator-equivalent.

## 1. Record host facts

```bash
docker version
docker info --format 'DockerRootDir={{.DockerRootDir}}'
docker info --format 'Runtimes={{json .Runtimes}}'
docker info --format 'VolumePlugins={{json .Plugins.Volume}}'
stat -c 'DockerSocketGID=%g' /var/run/docker.sock
findmnt -T "$(docker info --format '{{.DockerRootDir}}')"
```

Confirm `runsc` is present, the selected volume driver appears in VolumePlugins, and DockerRootDir is on the intended filesystem. Default Compose mounts `/var/lib/docker` read-only at the same path. If DockerRootDir differs, edit the bind mount to match exactly; otherwise host disk telemetry must remain unavailable.

## 2. Configure the worker

Set trusted secrets and immutable image references in the deployment environment (never commit them):

```dotenv
DOCKER_GID=<numeric group from stat>
SANDBOX_RUNTIME_TOKEN=<long random secret>
SANDBOX_RUNTIME_URL=http://runtime:8081
RUNTIME_VOLUME_DRIVER=<verified driver name>
RUNTIME_VOLUME_SIZE_OPTION=<driver-specific size option>
RUNTIME_VOLUME_SIZE_SUFFIX=M
RUNTIME_VOLUME_QUOTA_ENFORCED=true
RUNTIME_IMAGE_PYTHON=<image>@sha256:<64-hex-digest>
RUNTIME_IMAGE_NODE=<image>@sha256:<64-hex-digest>
RUNTIME_IMAGE_GO=<image>@sha256:<64-hex-digest>
RUNTIME_HOST_DISK_WARNING_FREE_PERCENT=15
SANDBOX_ORPHAN_CLEANUP_ENABLED=false
```

Set the quota flag to true only after the real over-limit write test passes. Each image must create `/workspace` owned by `10001:10001` and include `/bin/sh` and `timeout`. The quota probe image also needs `dd`.

## 3. Start and inspect the controller

```bash
docker compose --profile sandbox config
docker compose --profile sandbox up -d runtime
docker compose ps runtime
docker compose logs --tail=100 runtime
```

Check `GET /healthz` and authenticated `GET /v1/storage/health` and `GET /v1/host/storage/health` from the private Compose network. The health endpoint must report ready. Host storage must report `measurement_available=true` and a plausible Docker-root capacity. Do not publish 8081 to the internet to perform these checks.

## 4. Prove the volume quota

Use the exact production driver/options and a digest-pinned test image:

```bash
python3 runtime/verify_volume_quota.py \
  --driver "$RUNTIME_VOLUME_DRIVER" \
  --size-option "$RUNTIME_VOLUME_SIZE_OPTION" \
  --size-suffix "$RUNTIME_VOLUME_SIZE_SUFFIX" \
  --image "$RUNTIME_QUOTA_TEST_IMAGE"
```

A PASS means a 17 MiB write was rejected specifically by quota on a 16 MiB volume. Any other failure is inconclusive and blocks rollout. Verify the temporary container and volume were removed.

## 5. Workspace and isolation acceptance

Using a disposable control-plane account and database, test each template:

- Create workspace; verify Docker uses `runsc`, `--network none`, non-root UID 10001, read-only rootfs, and configured resource limits.
- Write/read a marker file, stop, start, and verify the marker persists.
- Expire/delete the workspace and verify both container and named volume are removed.
- Attempt network egress, cross-workspace file access, port publication, resource exhaustion and sandbox escape tests. All must fail safely.
- Run the concurrent admission test against real disposable PostgreSQL with `TEST_POSTGRES_URL`; SQLite is not sufficient evidence.

## 6. Orphan cleanup safety

Orphan scans are dry-run by default. Review several reports against the complete PostgreSQL workspace registry. Keep destructive cleanup disabled during restores, migrations, partial outages, or in-flight provisioning. Only enable `SANDBOX_ORPHAN_CLEANUP_ENABLED=true` after proving registry completeness and freshness and assigning an operator to monitor failures.

## 7. Evidence to retain

Record OS/kernel, Docker and gVisor versions, volume driver/version/options, DockerRootDir filesystem, image digests, quota-probe output, workspace/isolation test results, PostgreSQL concurrency result, and operator/date. Until every gate passes, keep workspace execution disabled for untrusted users.
