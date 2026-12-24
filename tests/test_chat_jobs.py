import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.dependencies import RequestPrincipal
from app.core import redis as redis_module
from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.models.chat_job import ChatJob
from app.schemas.chat import ChatCompletionRequest
from app.services import chat_jobs


class FakeRedis:
    def __init__(self, error=None):
        self.error = error
        self.entries = []

    async def xadd(self, stream, fields):
        if self.error:
            raise self.error
        self.entries.append((stream, fields))
        return "1-0"


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def setup_principal(db):
    user = User(fullname="Queue owner", email="queue-owner@example.test", password_hash="unused")
    organization = Organization(name="Queue workspace", owner=user)
    project = Project(name="Queue project", organization=organization)
    db.add(user)
    db.commit()
    return RequestPrincipal(user=user, project_id=project.id), project


def test_enqueue_chat_job_persists_request_and_publishes_message(monkeypatch):
    engine = make_db()
    fake = FakeRedis()
    monkeypatch.setattr(chat_jobs, "get_redis", lambda: fake)
    with Session(engine) as db:
        principal, project = setup_principal(db)
        job = asyncio.run(chat_jobs.enqueue_chat_job(
            db,
            principal,
            ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "hello"}]),
        ))
        assert job.status == "queued"
        assert job.project_id == project.id
        assert job.request_json["project_id"] == str(project.id)
        assert fake.entries[0][1]["job_id"] == str(job.id)
        assert chat_jobs.get_chat_job(db, principal.user.id, job.id).id == job.id


def test_enqueue_chat_job_marks_failed_if_redis_is_unavailable(monkeypatch):
    engine = make_db()
    fake = FakeRedis(error=redis_module.RedisError("offline"))
    monkeypatch.setattr(chat_jobs, "get_redis", lambda: fake)
    with Session(engine) as db:
        principal, project = setup_principal(db)
        with pytest.raises(HTTPException) as error:
            asyncio.run(chat_jobs.enqueue_chat_job(
                db,
                principal,
                ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "hello"}]),
            ))
        assert error.value.status_code == 503
        job = db.query(ChatJob).filter(ChatJob.project_id == project.id).one()
        assert job.status == "failed"
