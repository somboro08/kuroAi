import asyncio
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.providers.errors import ProviderRequestError
from app.services import resilience


class FakeRedis:
    def __init__(self, ttl=0):
        self.current_ttl = ttl
        self.failures = 0
        self.opened = False

    async def ttl(self, key):
        return self.current_ttl

    async def incr(self, key):
        self.failures += 1
        return self.failures

    async def expire(self, key, seconds):
        return True

    async def set(self, key, value, ex):
        self.opened = True
        self.current_ttl = ex

    async def delete(self, *keys):
        self.current_ttl = 0
        return len(keys)


def settings():
    return SimpleNamespace(
        circuit_breaker_enabled=True,
        circuit_breaker_failure_threshold=3,
        circuit_breaker_failure_window_seconds=30,
        circuit_breaker_open_seconds=20,
    )


def test_open_provider_circuit_rejects_requests(monkeypatch):
    fake = FakeRedis(ttl=12)
    monkeypatch.setattr(resilience, "get_redis", lambda: fake)
    monkeypatch.setattr(resilience, "get_settings", settings)

    with pytest.raises(HTTPException) as error:
        asyncio.run(resilience.check_provider_circuit("openai"))
    assert error.value.status_code == 503
    assert error.value.headers["Retry-After"] == "12"


def test_provider_circuit_opens_after_threshold_and_ignores_429(monkeypatch):
    fake = FakeRedis()
    monkeypatch.setattr(resilience, "get_redis", lambda: fake)
    monkeypatch.setattr(resilience, "get_settings", settings)

    async def run():
        await resilience.record_provider_failure("openai", ProviderRequestError("rate limited", 429))
        assert fake.failures == 0
        for _ in range(3):
            await resilience.record_provider_failure("openai", ProviderRequestError("upstream failed", 503))

    asyncio.run(run())
    assert fake.failures == 3
    assert fake.opened
