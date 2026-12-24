import asyncio
from types import SimpleNamespace
from uuid import uuid4

from app.services import response_cache


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.ttl = None

    async def get(self, key):
        return self.values.get(key)

    async def setex(self, key, ttl, value):
        self.values[key] = value
        self.ttl = ttl


def test_exact_cache_is_project_scoped_and_uses_configured_ttl(monkeypatch):
    project_a = uuid4()
    project_b = uuid4()
    messages = [{"role": "user", "content": "Explain a hash map"}]
    key_a = response_cache.build_chat_cache_key(project_a, "gpt-5", messages, 256)
    key_b = response_cache.build_chat_cache_key(project_b, "gpt-5", messages, 256)
    assert key_a != key_b

    fake = FakeRedis()
    monkeypatch.setattr(response_cache, "get_redis", lambda: fake)
    monkeypatch.setattr(response_cache, "get_settings", lambda: SimpleNamespace(response_cache_ttl_seconds=90))
    result = {"id": "cached", "model": "gpt-5", "choices": []}

    async def run():
        await response_cache.set_cached_chat_completion(key_a, result)
        return await response_cache.get_cached_chat_completion(key_a)

    assert asyncio.run(run()) == result
    assert fake.ttl == 90
