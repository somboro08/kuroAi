"""Periodic cleanup worker for expired isolated agent workspaces."""
import logging
import os
import time

from app.db.session import SessionLocal
from app.services.agent_workspaces import cleanup_expired_agent_workspaces, cleanup_orphaned_runtime_workspaces

logger = logging.getLogger("kuroai.workspace_cleaner")
POLL_INTERVAL_SECONDS = 30
ORPHAN_SWEEP_INTERVAL_SECONDS = 10 * 60


def destructive_orphan_cleanup_enabled() -> bool:
    """Require an explicit deployment opt-in before deleting orphan resources."""
    return os.getenv("SANDBOX_ORPHAN_CLEANUP_ENABLED", "false").strip().lower() == "true"


def run_worker() -> None:
    logger.info("KuroAI workspace cleaner started")
    # Reconciliation is report-only by default. Destructive deletion requires an
    # explicit operator opt-in after validating the control-plane DB snapshot.
    destructive_orphan_cleanup = destructive_orphan_cleanup_enabled()
    last_orphan_sweep = 0.0
    while True:
        try:
            with SessionLocal() as db:
                cleaned = cleanup_expired_agent_workspaces(db)
                if cleaned:
                    logger.info("Expired workspaces cleaned", extra={"count": cleaned})
                now = time.monotonic()
                if now - last_orphan_sweep >= ORPHAN_SWEEP_INTERVAL_SECONDS:
                    report = cleanup_orphaned_runtime_workspaces(db, dry_run=not destructive_orphan_cleanup)
                    logger.info("Runtime orphan reconciliation completed", extra={
                        "dry_run": not destructive_orphan_cleanup,
                        "orphan_count": report.get("orphan_count"),
                        "removed_count": len(report.get("removed_workspace_ids", [])),
                        "failure_count": len(report.get("failures", [])),
                    })
                    last_orphan_sweep = now
        except Exception:
            logger.exception("Workspace cleanup pass failed")
        time.sleep(POLL_INTERVAL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    run_worker()


if __name__ == "__main__":
    main()
