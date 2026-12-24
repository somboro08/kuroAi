from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import HTTPException
from redis.exceptions import RedisError

from app.api.dependencies import RequestPrincipal
from app.services import rate_limit


class FakeRedis:
    def __init__(self, result=0, error=None):
        self.result = result
        self.error = error
        self.call = None

    async def eval(self, script, numkeys, *args):
        self.call = (script, numkeys, args)
        if self.error:
            raise self.error
        return self.result


def principal():
    return RequestPrincipal(
        user=SimpleNamespace(id=uuid4()),
        api_key=SimpleNamespace(id=uuid4()),
        project_id=uuid4(),
    )


def test_rate_limit_checks_global_user_organization_project_and_api_key(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    monkeypatch.setattr(rate_limit, "get_settings", lambda: SimpleNamespace(
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
        rate_limit_global_per_window=1000,
        rate_limit_user_per_window=100,
        rate_limit_organization_per_window=80,
        rate_limit_project_per_window=50,
        rate_limit_api_key_per_window=40,
    ))

    import asyncio
    asyncio.run(rate_limit.enforce_request_limits(principal(), db=SimpleNamespace(scalar=lambda query: uuid4())))

    assert fake.call[1] == 5
    assert len(fake.call[2]) == 11  # Five scope limits plus the TTL.


def test_rate_limit_returns_retry_after_when_exceeded(monkeypatch):
    fake = FakeRedis(result=1)
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    monkeypatch.setattr(rate_limit, "get_settings", lambda: SimpleNamespace(
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
        rate_limit_global_per_window=1,
        rate_limit_user_per_window=1,
        rate_limit_organization_per_window=1,
        rate_limit_project_per_window=1,
        rate_limit_api_key_per_window=1,
    ))

    import asyncio
    with pytest.raises(HTTPException) as error:
        asyncio.run(rate_limit.enforce_request_limits(principal(), db=SimpleNamespace(scalar=lambda query: uuid4())))
    assert error.value.status_code == 429
    assert "Retry-After" in error.value.headers


def test_rate_limit_fails_closed_when_redis_is_unavailable(monkeypatch):
    fake = FakeRedis(error=RedisError("redis unavailable"))
    monkeypatch.setattr(rate_limit, "get_redis", lambda: fake)
    monkeypatch.setattr(rate_limit, "get_settings", lambda: SimpleNamespace(
        rate_limit_enabled=True,
        rate_limit_window_seconds=60,
        rate_limit_global_per_window=1000,
        rate_limit_user_per_window=100,
        rate_limit_project_per_window=50,
        rate_limit_api_key_per_window=40,
    ))

    import asyncio
    with pytest.raises(HTTPException) as error:
        asyncio.run(rate_limit.enforce_request_limits(principal()))
    assert error.value.status_code == 503
