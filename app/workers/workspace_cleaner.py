"""Periodic cleanup worker for expired isolated agent workspaces."""
import logging
import time

from app.db.session import SessionLocal
from app.services.agent_workspaces import cleanup_expired_agent_workspaces

logger = logging.getLogger("kuroai.workspace_cleaner")
POLL_INTERVAL_SECONDS = 30


def run_worker() -> None:
    logger.info("KuroAI workspace cleaner started")
    while True:
        try:
            with SessionLocal() as db:
                cleaned = cleanup_expired_agent_workspaces(db)
                if cleaned:
                    logger.info("Expired workspaces cleaned", extra={"count": cleaned})
        except Exception:
            logger.exception("Workspace cleanup pass failed")
        time.sleep(POLL_INTERVAL_SECONDS)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    run_worker()


if __name__ == "__main__":
    main()
