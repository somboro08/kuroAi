"""Distributed provider concurrency slots with bounded queue waiting."""
import asyncio
from contextlib import asynccontextmanager
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException, status
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis

_RELEASE_SCRIPT = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""


@asynccontextmanager
async def provider_concurrency_slot(provider: str):
    settings = get_settings()
    if not settings.provider_concurrency_enabled:
        yield
        return

    client = get_redis()
    token = uuid4().hex
    limit = max(1, settings.provider_max_concurrent_requests)
    lease = max(30, settings.provider_concurrency_lease_seconds)
    deadline = monotonic() + max(0.0, settings.provider_queue_wait_seconds)
    acquired_key = None

    try:
        while acquired_key is None:
            for slot in range(limit):
                key = f"kuroai:provider:slot:{provider}:{slot}"
                if await client.set(key, token, nx=True, ex=lease):
                    acquired_key = key
                    break
            if acquired_key is not None:
                break
            if monotonic() >= deadline:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=f"Provider '{provider}' is at its concurrency limit",
                    headers={"Retry-After": "2"},
                )
            await asyncio.sleep(0.1)
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Provider concurrency queue is temporarily unavailable",
            headers={"Retry-After": "2"},
        ) from exc

    try:
        yield
    finally:
        try:
            await client.eval(_RELEASE_SCRIPT, 1, acquired_key, token)
        except RedisError:
            # The lease expires automatically if Redis is unreachable during release.
            pass
