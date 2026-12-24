"""Persist and enqueue asynchronous non-streaming chat requests."""
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import RequestPrincipal
from app.core.redis import get_redis
from app.models.auth import Organization, Project
from app.models.chat_job import ChatJob
from app.schemas.chat import ChatCompletionRequest

CHAT_JOB_STREAM = "kuroai:chat:jobs"


async def enqueue_chat_job(db: Session, principal: RequestPrincipal, data: ChatCompletionRequest) -> ChatJob:
    if data.stream:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Queued chat jobs return a completed JSON response; streaming is not supported")
    project_id = data.project_id or principal.project_id
    if project_id is None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A project is required for queued chat jobs")
    if data.project_id is not None and principal.project_id is not None and data.project_id != principal.project_id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="API key is scoped to another project")
    project = db.scalar(
        select(Project)
        .join(Organization, Project.organization_id == Organization.id)
        .where(Project.id == project_id, Organization.owner_id == principal.user.id)
    )
    if project is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    normalized = data.model_copy(update={"project_id": project_id})
    job = ChatJob(
        id=uuid4(),
        user_id=principal.user.id,
        project_id=project_id,
        api_key_id=principal.api_key.id if principal.api_key else None,
        request_json=normalized.model_dump(mode="json"),
        status="queued",
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    try:
        await get_redis().xadd(CHAT_JOB_STREAM, {"job_id": str(job.id)})
    except RedisError as exc:
        job.status = "failed"
        job.error = "Queue service is unavailable; submit the job again"
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Chat job queue is temporarily unavailable",
            headers={"Retry-After": "5"},
        ) from exc
    return job


def get_chat_job(db: Session, user_id: UUID, job_id: UUID) -> ChatJob:
    job = db.scalar(
        select(ChatJob)
        .join(Project, ChatJob.project_id == Project.id)
        .join(Organization, Project.organization_id == Organization.id)
        .where(ChatJob.id == job_id, Organization.owner_id == user_id)
    )
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat job not found")
    return job
