"""Redis-backed provider circuit breakers; fail open if Redis is unavailable."""
import logging

from fastapi import HTTPException, status
from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis
from app.providers.errors import ProviderRequestError

logger = logging.getLogger(__name__)


async def check_provider_circuit(provider: str) -> None:
    settings = get_settings()
    if not settings.circuit_breaker_enabled:
        return
    try:
        ttl = await get_redis().ttl(f"kuroai:circuit:open:{provider}")
    except RedisError:
        logger.warning("Redis unavailable while checking provider circuit", extra={"provider": provider})
        return
    if ttl and ttl > 0:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Provider '{provider}' is temporarily unavailable",
            headers={"Retry-After": str(ttl)},
        )


async def record_provider_success(provider: str) -> None:
    if not get_settings().circuit_breaker_enabled:
        return
    try:
        client = get_redis()
        await client.delete(f"kuroai:circuit:failures:{provider}")
        await client.delete(f"kuroai:circuit:open:{provider}")
    except RedisError:
        logger.warning("Could not reset provider circuit state", extra={"provider": provider})


async def record_provider_failure(provider: str, error: ProviderRequestError) -> None:
    settings = get_settings()
    if not settings.circuit_breaker_enabled:
        return
    # 4xx responses are request/quota feedback, not provider-health failures.
    if error.status_code is not None and error.status_code < 500:
        return
    try:
        client = get_redis()
        key = f"kuroai:circuit:failures:{provider}"
        failures = await client.incr(key)
        if failures == 1:
            await client.expire(key, max(1, settings.circuit_breaker_failure_window_seconds))
        if failures >= max(1, settings.circuit_breaker_failure_threshold):
            await client.set(
                f"kuroai:circuit:open:{provider}",
                "1",
                ex=max(1, settings.circuit_breaker_open_seconds),
            )
    except RedisError:
        logger.warning("Could not record provider circuit failure", extra={"provider": provider})
