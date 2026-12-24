"""Redis Streams worker for queued KuroAI chat completions."""
import asyncio
import logging
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import HTTPException
from redis.exceptions import ResponseError, RedisError
from sqlalchemy.orm import Session

from app.core.redis import get_redis
from app.db.session import SessionLocal
from app.models.auth import User
from app.models.chat_job import ChatJob
from app.schemas.chat import ChatCompletionRequest
from app.services.chat import create_chat_completion
from app.services.chat_jobs import CHAT_JOB_STREAM

logger = logging.getLogger("kuroai.chat_worker")
GROUP = "kuroai-chat-workers"
RECLAIM_IDLE_MS = 900_000


async def _ack(client, message_id: str) -> None:
    await client.xack(CHAT_JOB_STREAM, GROUP, message_id)


async def process_message(client, message_id: str, fields: dict) -> None:
    raw_job_id = fields.get("job_id")
    try:
        job_id = UUID(str(raw_job_id))
    except (ValueError, TypeError):
        await _ack(client, message_id)
        return

    with SessionLocal() as db:
        job = db.get(ChatJob, job_id)
        if job is None or job.status in {"succeeded", "failed"}:
            await _ack(client, message_id)
            return
        if job.status == "running":
            # A previous worker died mid-request. Do not replay a possibly billed upstream call.
            job.status = "failed"
            job.error = "Worker interrupted during execution; submit a new job"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            await _ack(client, message_id)
            return
        if job.status != "queued":
            await _ack(client, message_id)
            return

        job.status = "running"
        job.started_at = datetime.now(timezone.utc)
        db.commit()
        user = db.get(User, job.user_id)
        if user is None or not user.is_active:
            job.status = "failed"
            job.error = "Job owner is no longer active"
            job.completed_at = datetime.now(timezone.utc)
            db.commit()
            await _ack(client, message_id)
            return

        try:
            data = ChatCompletionRequest.model_validate(job.request_json)
            result = await create_chat_completion(
                db,
                user,
                data,
                api_key_id=job.api_key_id,
                authenticated_project_id=job.project_id,
            )
            job.result_json = result
            job.status = "succeeded"
        except HTTPException as exc:
            db.rollback()
            job = db.get(ChatJob, job_id)
            job.status = "failed"
            job.error = str(exc.detail)[:500]
        except Exception:
            db.rollback()
            logger.exception("Queued chat job failed", extra={"job_id": str(job_id)})
            job = db.get(ChatJob, job_id)
            job.status = "failed"
            job.error = "Unexpected worker error"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

    await _ack(client, message_id)


async def run_worker() -> None:
    client = get_redis()
    consumer = f"worker-{uuid4().hex[:12]}"
    try:
        await client.xgroup_create(CHAT_JOB_STREAM, GROUP, id="0-0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise

    logger.info("KuroAI chat worker started", extra={"consumer": consumer})
    while True:
        try:
            # Reclaim abandoned deliveries after the maximum normal provider request window.
            reclaimed = await client.xautoclaim(
                CHAT_JOB_STREAM,
                GROUP,
                consumer,
                min_idle_time=RECLAIM_IDLE_MS,
                start_id="0-0",
                count=10,
            )
            for message_id, fields in reclaimed[1]:
                try:
                    await process_message(client, message_id, fields)
                except Exception:
                    logger.exception("Failed to process reclaimed chat job message")

            batches = await client.xreadgroup(
                GROUP,
                consumer,
                {CHAT_JOB_STREAM: ">"},
                count=1,
                block=5000,
            )
            for _, messages in batches:
                for message_id, fields in messages:
                    try:
                        await process_message(client, message_id, fields)
                    except Exception:
                        logger.exception("Failed to process chat job message")
        except RedisError:
            logger.exception("Redis queue unavailable; worker will retry")
            await asyncio.sleep(2)


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    asyncio.run(run_worker())


if __name__ == "__main__":
    main()
