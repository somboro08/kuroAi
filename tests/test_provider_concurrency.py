import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.services import provider_concurrency


class FakeRedis:
    def __init__(self, acquire=True):
        self.acquire = acquire
        self.released = []

    async def set(self, key, value, nx=False, ex=None):
        return self.acquire

    async def eval(self, script, numkeys, key, token):
        self.released.append((key, token))
        return 1


def test_provider_concurrency_slot_acquires_and_releases(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(provider_concurrency, "get_redis", lambda: fake)
    monkeypatch.setattr(provider_concurrency, "get_settings", lambda: SimpleNamespace(
        provider_concurrency_enabled=True,
        provider_max_concurrent_requests=2,
        provider_queue_wait_seconds=0,
        provider_concurrency_lease_seconds=600,
    ))

    async def run():
        async with provider_concurrency.provider_concurrency_slot("openai"):
            assert not fake.released

    asyncio.run(run())
    assert len(fake.released) == 1


def test_provider_concurrency_slot_rejects_full_queue(monkeypatch):
    fake = FakeRedis(acquire=False)
    monkeypatch.setattr(provider_concurrency, "get_redis", lambda: fake)
    monkeypatch.setattr(provider_concurrency, "get_settings", lambda: SimpleNamespace(
        provider_concurrency_enabled=True,
        provider_max_concurrent_requests=1,
        provider_queue_wait_seconds=0,
        provider_concurrency_lease_seconds=600,
    ))

    async def run():
        async with provider_concurrency.provider_concurrency_slot("openai"):
            pass

    with pytest.raises(HTTPException) as error:
        asyncio.run(run())
    assert error.value.status_code == 503
    assert error.value.headers["Retry-After"] == "2"
