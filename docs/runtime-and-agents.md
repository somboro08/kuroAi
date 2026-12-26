# KuroAI runtime, coding agents and model evaluation

## Architecture boundary

KuroAI is the model gateway and billing/control plane. It stores provider credentials on the server, selects provider adapters, enforces quotas, records token usage and charges the project wallet. Before chat, streaming or embedding calls, it atomically reserves estimated wallet funds under a row lock; concurrent requests therefore cannot spend the same available balance. A coding-agent client remains responsible for repository access, file changes, terminal commands, tests, Git operations and the user approval flow.

KuroAI does **not** execute arbitrary tool arguments or shell commands. Run those tools in a separate isolated workspace/container controlled by the coding-agent runtime.

### Isolated runtime implementation (experimental, opt-in)

The repository now contains a separate controller in `runtime/`. It exposes only authenticated workspace creation and deletion; it does not expose a shell, exec, file-transfer or port-forwarding API. The API service never mounts the Docker socket. The controller is a separate Compose service behind the private Compose network and is disabled unless the `sandbox` profile is explicitly enabled.

The controller uses Docker Engine only as an adapter and **forces `--runtime=runsc` on every workspace**. It never retries with `runc`. Before provisioning, it verifies that Docker reports the `runsc` runtime and that all three template images are configured with immutable `@sha256:` digests. Images must be pulled and verified on the dedicated runtime host before the profile is enabled. Client payloads cannot choose images, commands, mounts, environment variables or networking.

Each workspace is configured with `--network none`, a read-only root filesystem, UID/GID 10001, dropped Linux capabilities, `no-new-privileges`, PID/CPU/RAM limits, bounded tmpfs mounts and no published ports. The writable `/workspace` is a Docker named volume labelled with the KuroAI workspace ID. Stopping a workspace preserves this volume; resuming starts the same container and retains its files. Expiry deletion removes the managed volume by workspace UUID, even when provisioning failed before a container ID was persisted; the cleanup operation validates Docker volume and container labels before removal. Docker-reported volume usage is exposed through the private runtime API when the volume driver supports UsageData; otherwise the metric is explicitly unknown, never reported as zero. This is observability only, not an enforced quota. It survives container stop/restart on the same Docker host, but is not a backup or cross-host replica. Le control plane KuroAI expose les routes authentifiées `/api/v1/agent-tasks/workspaces/{id}/exec`, `/files/write` et `/files/read`. Elles vérifient le propriétaire, le projet, l'état actif de la tâche et l'état `ready` du workspace, appliquent les rate limits projet, puis relaient les requêtes au runtime avec le secret serveur. Les routes privées Runtime `/v1/workspaces/{id}/exec`, `/files/write` et `/files/read` ne sont jamais appelées directement depuis le navigateur. Paths must be relative to `/workspace`, traversal and absolute paths are rejected, and each file is capped at 180 KiB (binary-safe). The controller invokes fixed in-container base64 commands; it does not accept a host path, Docker mount or arbitrary transfer command. Before command execution, file access or deletion, it inspects the container's `kuroai.managed=true` label and rejects any container not created by this runtime. The workspace filesystem persists across stop/start, but is removed at expiry. The runtime exposes authenticated `POST /v1/workspaces/{id}/stop` and `/start` operations. Stop retains the named volume; start resumes the same container. Expiry cleanup and runtime DELETE remove both container and managed volume. The authenticated `POST /v1/workspaces/{id}/exec` endpoint now accepts an argument vector (not a host shell string), a working directory restricted to `/workspace`, bounded stdin, a 1–120 second timeout and a maximum 256 KiB combined stdout/stderr response. The controller starts `docker exec` with an argv array and no host shell; an in-container `timeout` wrapper enforces the command deadline even if the HTTP client disconnects. If the output cap is reached, the controller closes the Docker exec stream; the in-container timeout still bounds the remaining process lifetime. Curated images must include a compatible `timeout` utility (GNU coreutils or BusyBox). The controller never accepts client-provided environment variables, mounts, image names or Docker options. Commands themselves are intentionally arbitrary *inside the gVisor workspace*; this is the agent's execution surface, not a host command interface. The control-plane cleaner is the authoritative expiry mechanism. The authenticated KuroAI heartbeat endpoint renews `expires_at` from the last accepted activity; the runtime does not run a second fixed container-label TTL because Docker labels cannot be safely renewed in place. If the control-plane cleaner is unavailable, expiry enforcement is delayed, so production deployment must monitor that worker and alert on stale leases.

**Important deployment boundary:** access to `/var/run/docker.sock` is effectively host-administrator access. The socket is mounted only in the isolated controller, never in FastAPI, but the controller must still run on a dedicated, disposable Linux worker/VM with no production workloads or sensitive host mounts. Do not enable this Compose profile on a shared production Docker host. A production rollout still requires host hardening, verified gVisor installation, image provenance, egress tests, resource-exhaustion tests and security review. This implementation is an integration foundation, not a claim that sandbox escape resistance has been independently proven.

To enable the optional Compose service, configure `DOCKER_GID` (the numeric group ID from `stat -c %g /var/run/docker.sock`), `SANDBOX_RUNTIME_TOKEN`, `SANDBOX_RUNTIME_URL=http://runtime:8081`, and the three `RUNTIME_IMAGE_*` variables with digest-pinned image references, then install/configure gVisor on the dedicated Linux host (for Docker, register `runsc` as a runtime and verify `docker info` lists it). Start with `docker compose --profile sandbox up -d`. The API continues to fail closed with HTTP 503 if the runtime is not configured or reports itself unready. Do not expose port 8081 publicly.

KuroAI now includes a workspace control plane: budgeted agent tasks can request, list, inspect and stop workspace sessions through /api/v1/agent-tasks/{task_id}/workspaces and /api/v1/agent-tasks/workspaces/{workspace_id}. Workspace metadata is persisted in PostgreSQL by migration 0012_agent_workspaces; migration 0013 adds `last_activity_at` for renewable idle leases. The owner can renew a ready workspace with `POST /api/v1/agent-tasks/workspaces/{workspace_id}/heartbeat`; renewal is rejected for expired, stopped, failed, or inactive-task workspaces. Templates are allowlisted (python, node, go); CPU, memory and disk limits are selected by server configuration, never by the client. Workspace admission is also capped per user and project, with separate limits on simultaneous provisioning. `disk_limit_mb` is currently metadata only: Docker's generic local named-volume driver does not enforce it. Do not run untrusted multi-tenant workloads until a quota-aware storage backend (for example XFS project quotas on a verified `pquota` mount, or a tested quota-capable volume driver) is installed. Only one provisioning/ready workspace is allowed per task. Ownership is checked on every operation. The API delegates provisioning and deletion to a separately configured runtime using a server-side bearer token (SANDBOX_RUNTIME_URL, SANDBOX_RUNTIME_TOKEN); when it is not configured, provisioning fails closed with HTTP 503. The expected runtime contract is POST /v1/workspaces with workspace ID, allowlisted template, idle timeout and resource limits, returning an opaque safe id and status (provisioning or ready); DELETE /v1/workspaces/{id} stops it. A separate `workspace-cleaner` process checks expired sessions every 30 seconds, asks the runtime to delete them, and only marks them expired after a successful deletion response. Failed deletions remain eligible for retry; they are not silently marked as cleaned. The runtime URL must resolve only to a private trusted service, and its token must never be exposed to clients. This control plane is not itself a sandbox: no shell, file or terminal endpoint is exposed by KuroAI, and actual execution remains unavailable until a separately deployed runtime proves the isolation requirements below. Use workspace-scoped filesystem access, a command allowlist, non-root users, CPU/memory/time limits, restricted network egress, no production secrets by default, and an auditable approval boundary for destructive operations.

## Provider credentials and key pools

KuroAI cannot provision free upstream API credentials. Free tiers, trials and promotional credits are controlled by each provider and remain subject to its verification and quota rules. For prototyping, use provider-issued trial credits or your own eligible free-tier accounts; never assume unlimited free inference.

Keep `OPENAI_API_KEY`, `ANTHROPIC_API_KEY` and `GEMINI_API_KEY` in server-side environment secrets. Optional `*_API_KEYS` variables accept comma-separated keys belonging to accounts you control. KuroAI rotates the configured pool for each request and retries with the next key only after an authentication (`401`/`403`) or quota (`429`) response. Streaming may switch credentials only before its first event; once output has started, it is never restarted. A per-credential Redis concurrency slot complements the provider-wide slot when concurrency controls are enabled. Rotation order is process-local (not a globally coordinated account scheduler), so replicas can still select the same key at the same time. Never send provider keys to browser/mobile clients or commit them to Git.

Key rotation is not a way to evade provider terms, quotas or billing controls. Keys from separate accounts should only be pooled when the account owners and provider terms permit it. A 429 remains a provider quota response; KuroAI retries with bounded backoff and honours numeric `Retry-After` values, then tries another configured key if available. This does not remove provider-level quotas or guarantee that another key/account has capacity.

## Gateway protections

The gateway now has:
- Redis fixed-window request limits across global, user, organization, project and API-key scopes.
- Bounded provider retries for network failures, 429 and 5xx responses. Streaming is retried only before any stream data is emitted, preventing duplicate partial output.
- Redis-backed provider circuit breakers. 429 responses do not count as provider-health failures.
- Optional distributed provider concurrency slots with a bounded wait, to smooth bursts before a request is sent upstream.

Enable these controls only after Redis is reachable:

```dotenv
RATE_LIMIT_ENABLED=true
PROVIDER_CONCURRENCY_ENABLED=true
PROVIDER_MAX_CONCURRENT_REQUESTS=20
PROVIDER_QUEUE_WAIT_SECONDS=10
CIRCUIT_BREAKER_ENABLED=true
```

The limits are configurable through the corresponding `RATE_LIMIT_*`, `PROVIDER_*` and `CIRCUIT_BREAKER_*` environment variables. The concurrency slots provide bounded admission/waiting both per provider and, for configured key pools, per credential. These controls smooth bursts; they do not create upstream capacity or guarantee a specific throughput target. For durable asynchronous completions, KuroAI also exposes `POST /api/v1/chat/jobs` and `GET /api/v1/chat/jobs/{id}` backed by Redis Streams and a separate worker (`python -m app.workers.chat_worker`, included in Docker Compose). The worker stores status/result in PostgreSQL, acknowledges completed messages, and marks abandoned in-flight jobs failed rather than replaying a possibly billed upstream request. Configure Redis persistence/managed durability for production.

## Complexity-based routing

Automatic routing is opt-in. Configure a model for each route, using real catalog slugs:

```dotenv
MODEL_ROUTING_ENABLED=true
MODEL_ROUTING_JSON={"simple":"gpt-5-mini","balanced":"claude-sonnet-4","complex":"gpt-5"}
```

Then send `"model": "auto"` to `POST /api/v1/chat/completions`. The current deterministic heuristic routes tool calls, long contexts and long conversations to the complex route; short simple prompts to simple; and the remainder to balanced.

Before routing, KuroAI verifies that the chosen model is active, has explicitly verified Chat support, has compatible streaming/tool capability when requested, and has configured non-zero pricing. The response's `model` field identifies the model actually selected. Automatic routing remains disabled by default; review route assignments against your own workload and current provider pricing before enabling it.

Non-streaming requests can use an explicit one-hop fallback map through `MODEL_FALLBACKS_JSON`, for example `{"gpt-5":"claude-sonnet-4"}`. Fallback is attempted only after retryable upstream failures (network errors, 429 or 5xx), never for ordinary 4xx validation errors. KuroAI verifies that the alternate model is active, chat/tool capable as requested and priced, and reserves the higher estimated cost before starting. Streaming has no automatic failover, because switching after a response begins could duplicate or corrupt partial output. Fallback is disabled by default.

## Coding-agent tool protocol

Chat completions accept OpenAI-compatible `tools` and `tool_choice` fields. The tool schema must be registered as verified on the model in the admin catalog. OpenAI-compatible and Anthropic adapters normalize tool definitions, tool-call results and streaming deltas into the same OpenAI-style protocol. Gemini tool calling remains disabled until its adapter has equivalent request/response/streaming normalization and tests.

Typical loop:

1. Create a budgeted task with `POST /api/v1/agent-tasks` using a project ID, maximum FCFA budget and maximum model iterations.
2. Send interactive requests to `POST /api/v1/chat/completions`, or queue a long-running call with `POST /api/v1/chat/jobs` using the returned `agent_task_id`, model, messages and tools. The queued endpoint returns HTTP 202 with a job ID; poll `GET /api/v1/chat/jobs/{id}` until status is `succeeded` or `failed`.
3. If the model returns `finish_reason: "tool_calls"`, execute only the named tool in your isolated agent runtime.
4. Execute the named tool only inside the isolated runtime. Report its `tool_name`, `duration_ms`, `success` and measured `reported_cost_fcfa` to `POST /api/v1/agent-tasks/{id}/tools`. These tool costs are client-reported telemetry, not independently verified by KuroAI.
5. Append the assistant tool-call message and a `role: "tool"` result message carrying the matching `tool_call_id`.
6. Continue the conversation until the agent finishes or the task budget/iteration limit is reached.
7. Mark the task `completed` or `cancelled` using `PATCH /api/v1/agent-tasks/{id}`.

Task budgets reserve an estimated cost before a model call, settle against actual token usage afterwards, and count failed attempts toward the iteration limit. Independently, wallet reservations protect the organization balance across concurrent chat, streaming and embedding requests. A successful request releases its hold and records the actual debit; provider failures and cancellations release the hold without charging. The reservation lease expires after 24 hours and expired holds are released lazily during a new reservation or wallet-summary read. The wallet summary exposes gross balance, reserved funds and spendable balance separately. If actual usage exceeds the reservation and other outstanding holds leave insufficient funds, KuroAI charges only the amount still available and records the uncollected remainder in reservation metadata; operators should monitor this edge case and tune estimation conservatively. The project wallet remains the final billing authority. Usage records include task ID and tool-call count. Agent task summaries include model spend, reported tool spend, and total budget usage. Tool execution costs are self-reported by the agent runtime and must not be treated as independently metered. Tool calls are model outputs; KuroAI does not execute them.

## Cost and context discipline

- Set a conservative `max_tokens` for each step.
- Keep the model context focused on files, symbols and test output relevant to the current task.
- Summarize older agent history rather than resending full terminal logs and repository snapshots.
- Use a smaller model for classification, extraction and simple edits only when your benchmark shows acceptable quality.
- Exact response caching is opt-in per request (`cache: true`) and disabled by default. It requires `RESPONSE_CACHE_ENABLED=true`, `temperature: 0`, non-streaming system/user messages, no tools and a project scope. Keys are isolated by project, model and complete prompt; TTL is configurable. Cache hits are recorded with zero upstream/customer token cost. Only opt in when the prompt and response are safe to retain briefly in Redis; the TTL is bounded. Semantic caching is deliberately not enabled because approximate matches can change correctness or leak context.
- Reserve frontier models for difficult planning, architecture and high-risk changes.
- Use task budgets and iteration caps for agent loops; do not rely only on wallet balance.
- Provider-native prompt caching is separate from KuroAI's exact response cache and remains provider/model-specific; do not assume every provider or request is cacheable.

## Benchmarking robustness

Run the included benchmark harness against a JSONL dataset:

```bash
python scripts/evaluate_models.py \
  --base-url https://your-kuroai-host \
  --api-key "$KUROAI_API_KEY" \
  --project-id "$KUROAI_PROJECT_ID" \
  --dataset evals/sample.jsonl \
  --models gpt-5-mini,gpt-5,auto \
  --output benchmark-report.json
```

Optional `--input-rate` and `--output-rate` flags accept FCFA per million tokens and must match the rates you want to compare; they are not fetched or invented by the script. The report includes HTTP success, expected-answer checks, JSON validity, tool-call checks, p50/p95 latency, token totals and estimated FCFA cost.

Build a representative private dataset for your workloads. Include:
- Normal tasks and edge cases with ambiguous/long prompts.
- JSON/schema adherence and tool-call argument validity.
- Prompt-injection attempts and data-exfiltration attempts relevant to your agent tools.
- Coding tasks with reproducible tests, expected diffs and regression checks.
- Human-reviewed samples and A/B comparisons.

Do not rank models from one aggregate score alone. Track first-pass task success, regression rate, tool-call correctness, latency, tokens and cost per successful task. A model judge can help triage results, but calibrate it against human reviews. Run destructive or security-sensitive tool tests only in disposable sandboxes.

## Operational rollout

1. Apply Alembic migrations through `0012_agent_workspaces`.
2. Configure provider keys and non-zero pricing for models you intend to expose.
3. Start the `worker` service and verify queued jobs reach `succeeded` or `failed`; start `workspace-cleaner` and verify expired sessions are deleted by the runtime.
4. Before enabling workspace creation, deploy a separate sandbox runtime that implements the documented private HTTP contract and passes isolation, egress, resource-limit, timeout and cleanup tests. Set `SANDBOX_RUNTIME_URL` and `SANDBOX_RUNTIME_TOKEN` only in the API service environment. The workspace control plane returns 503 until both are configured.
4. Mark model capabilities only after provider/model verification.
5. Test rate limiting, provider retries, circuit opening and concurrency under controlled load.
6. Enable Redis-backed controls in staging before production.
7. Benchmark candidate model routes on your own workload and compare cost per successful task.


### Persistent workspace storage and quota boundary

Workspace files are stored in a dedicated Docker named volume (`kuroai-ws-data-<workspace UUID>`), with ownership labels checked before reuse or deletion. A stopped workspace retains its container and volume; the authenticated resume endpoint restarts that exact container. Expiry cleanup permanently removes the container and its KuroAI-labelled volume. This survives container restarts on the same Docker host but is not a backup, does not migrate across hosts, and is not replicated. The runtime now refuses readiness unless an operator-configured non-local Docker volume driver is present in Docker's `Plugins.Volume` list, `RUNTIME_VOLUME_QUOTA_ENFORCED=true` is explicitly set, and each workspace volume is created and revalidated with the configured size option (`RUNTIME_VOLUME_SIZE_OPTION`, default `size`) and suffix (`RUNTIME_VOLUME_SIZE_SUFFIX`, default `M`). This is an integration contract, not proof that an arbitrary plugin actually enforces hard limits: the operator must validate the selected driver's semantics and test that writes beyond the limit fail. Docker's generic local driver is rejected. The previous tmpfs enforced a size cap but was ephemeral; persistent volumes require a quota-capable storage backend (for example, XFS project quotas or a volume driver with enforced quotas). Until that host-level quota layer is installed and integration-tested, `disk_limit_mb` is metadata/admission intent, not a hard storage safety boundary. Do not enable untrusted multi-tenant execution on a host without this quota control.

Stopped workspaces are retained for 24 hours by default. The stop operation sets the retention deadline; the workspace cleaner permanently deletes the stopped container and its volume after that deadline. Resumption is rejected after retention expires. This is a retention policy, not a backup or recovery guarantee.


Curated runtime images must create `/workspace` in the image layer and set it to UID/GID `10001:10001` before publication (for example, `RUN mkdir -p /workspace && chown 10001:10001 /workspace`). Docker populates a new empty named volume from the image mountpoint; without the correct ownership, the non-root workspace process may be unable to write. Verify this for every digest-pinned template image before enabling the runtime.


### Workspace storage telemetry

The owner-scoped control-plane endpoint `GET /api/v1/agent-tasks/workspaces/{workspace_id}/storage` proxies to the private runtime storage endpoint. It returns the configured disk limit, measured bytes when the volume driver supplies Docker `UsageData`, a percentage and an 80% near-limit warning. If the driver cannot measure usage, the API returns `measurement_available=false` and null usage/percentage; it never substitutes zero. `quota_enforced` reflects the runtime's configured and loaded quota-aware volume driver plus per-volume driver/size-option metadata. This is an operational attestation, not an independent proof that a third-party plugin enforces hard quotas: production rollout must validate the selected driver's documented semantics and perform an over-limit write test on the actual Linux host. The private runtime token and volume name are not returned to API clients.


### Host storage alerts and orphan maintenance

The private runtime exposes GET /v1/host/storage/health. It reads Docker's DockerRootDir and measures the filesystem with the host disk-usage API. low_disk becomes true at or below RUNTIME_HOST_DISK_WARNING_FREE_PERCENT (default 15%, clamped to 1–50%). If the Docker data-root is remote, inaccessible, or the host metric cannot be read, the endpoint returns measurement_available=false and null metrics; it must not be interpreted as healthy. Operators should scrape this endpoint and alert on low_disk=true or unavailable measurements. This is a host-filesystem signal, distinct from per-volume UsageData.

The authenticated private endpoint POST /v1/maintenance/orphans accepts the authoritative set of workspace UUIDs still present in the control-plane database. It defaults to dry_run=true and reports only KuroAI-labelled volumes/containers whose workspace UUID is absent from that registry. After reviewing the report, an operator may set dry_run=false; the runtime revalidates ownership labels and removes the matching container(s) and volume. Never call destructive cleanup with an incomplete or stale registry snapshot. Failed removals are returned individually for retry; malformed/unlabelled Docker resources are ignored.

Provisioning records are now considered stuck after SANDBOX_PROVISIONING_TIMEOUT_SECONDS (default 600 seconds, bounded 60–3600), even when their general workspace lease has not expired. The existing workspace cleaner attempts runtime deletion before marking them expired; failures are logged and remain retryable. Monitor cleaner logs and alert on repeated failures and on provisioning records older than this threshold.

Admission uses transaction-scoped row locks on the owning user and project before counting active/provisioning workspaces and inserting the new provisioning record. PostgreSQL is required for this serialization guarantee; SQLite tests validate policy limits but do not prove concurrent production behavior. Run a multi-request admission test against the actual PostgreSQL deployment before enabling high concurrency.


The workspace-cleaner performs a destructive orphan reconciliation every 10 minutes after its initial pass. It sends the runtime the complete set of workspace UUIDs currently persisted in PostgreSQL; the runtime removes only managed containers/volumes whose UUID is absent from that set. The operation logs discovered, removed and failed counts. Keep the workspace-cleaner running as a required production service, alert if its logs stop, and retain the runtime token exclusively in the API/cleaner environment.

For safety, destructive reconciliation refuses an empty workspace registry unless SANDBOX_ORPHAN_CLEANUP_ALLOW_EMPTY_REGISTRY=true is explicitly set in the cleaner environment. This prevents a transiently misconfigured/empty control-plane database from deleting every runtime workspace. Dry-run remains available with an empty registry.


### Dedicated Linux worker validation runbook

Do not enable the sandbox profile on the API host or a shared Docker host. Use a dedicated, disposable Linux VM/worker with no production workloads or sensitive host mounts. The Docker socket grants host-administrator-equivalent access to the runtime controller.

1. Install Docker Engine and gVisor on the worker. Configure Docker's runtime registration so `docker info --format '{{json .Runtimes}}'` lists `runsc`. Confirm the selected volume driver is installed and appears in `docker info --format '{{json .Plugins.Volume}}'`. Record `DockerRootDir` from `docker info -f '{{.DockerRootDir}}'` and confirm the Compose read-only mount at `/var/lib/docker` matches it. If DockerRootDir is different, change the Compose bind mount to that exact host path and container path before startup; otherwise host disk telemetry must remain unavailable rather than reporting container-overlay capacity.
2. Confirm the Docker socket group and configure `DOCKER_GID=$(stat -c '%g' /var/run/docker.sock)`. The controller runs as UID/GID 10001 and receives this supplementary group. Do not make the socket world-writable.
3. Configure `SANDBOX_RUNTIME_TOKEN` with a long random secret, `SANDBOX_RUNTIME_URL=http://runtime:8081`, `RUNTIME_VOLUME_DRIVER` with the verified quota-capable driver, `RUNTIME_VOLUME_SIZE_OPTION` and `RUNTIME_VOLUME_SIZE_SUFFIX` according to that driver's documentation, and `RUNTIME_VOLUME_QUOTA_ENFORCED=true` only after operator validation. Set all three `RUNTIME_IMAGE_*` values to immutable digest-pinned images. Each image must include `/bin/sh`, `timeout`, and the tools required by its template; `/workspace` must be owned by 10001:10001.
4. Ensure the Docker data root is mounted read-only into the runtime container at the same absolute path. The default Compose file assumes `/var/lib/docker`; custom DockerRootDir paths require an explicit Compose edit. Never expose port 8081 publicly. Keep `SANDBOX_RUNTIME_URL` and `SANDBOX_RUNTIME_TOKEN` only in trusted API/cleaner environments.
5. Start only the controller initially: `docker compose --profile sandbox up -d runtime`. Check `docker compose ps runtime`, `docker compose logs --tail=100 runtime`, `curl -fsS http://127.0.0.1:8081/healthz` (if you use a temporary local-only tunnel/port mapping; do not add a public listener), and authenticated `GET /v1/storage/health` plus `GET /v1/host/storage/health` from inside the private Compose network. Readiness must show gVisor and the configured driver; host storage telemetry must report `measurement_available=true` and a plausible Docker-root filesystem size.
6. Run the quota probe from the repository checkout on the worker using the same driver and a digest-pinned test image that contains `/bin/sh` and `dd`: `python3 runtime/verify_volume_quota.py --driver "$RUNTIME_VOLUME_DRIVER" --size-option "$RUNTIME_VOLUME_SIZE_OPTION" --size-suffix "$RUNTIME_VOLUME_SIZE_SUFFIX" --image "$RUNTIME_QUOTA_TEST_IMAGE"`. A PASS requires the 17 MiB write to fail specifically with quota exhaustion against a 16 MiB volume. INCONCLUSIVE or FAIL blocks rollout. The script creates and removes a uniquely named temporary volume; inspect Docker afterward to confirm cleanup.
7. Before creating real workspaces, verify the database-backed control-plane registry and backup/restore procedure. Orphan reconciliation is report-only by default. `SANDBOX_ORPHAN_CLEANUP_ENABLED=true` is a separate, explicit opt-in for destructive reconciliation; do not enable it until operators have reviewed repeated dry-run reports and can prove the PostgreSQL registry is complete and current. Never enable destructive reconciliation during restore, migration, partial outage or while workspace provisioning is in flight.
8. Exercise one disposable workspace per template through the authenticated control-plane API. Verify create, write/read, stop, start, persistence of a marker file, expiry deletion and volume removal. Verify a workspace cannot reach the network, cannot access another workspace's files, cannot exceed CPU/RAM/PID limits, and cannot publish ports. Run escape and resource-exhaustion tests only in this disposable worker.
9. Run the PostgreSQL admission concurrency test with `TEST_POSTGRES_URL` pointing to a dedicated disposable PostgreSQL database. Confirm simultaneous requests cannot exceed user/project caps. SQLite CI passing is not evidence of PostgreSQL row-lock behavior.
10. Keep the runtime disabled for untrusted multi-tenant execution until all host-level checks pass, logs and alerts are wired, and an independent security review accepts the isolation boundary. Record the worker OS/kernel, Docker and gVisor versions, volume driver/version/options, image digests, test output and operator/date in the deployment record.

The automated cleaner now performs orphan reconciliation in dry-run mode unless `SANDBOX_ORPHAN_CLEANUP_ENABLED=true` is explicitly set. Expired-workspace cleanup remains active and retries runtime deletion failures. This distinction prevents a transiently incomplete database snapshot from automatically deleting every runtime workspace.
