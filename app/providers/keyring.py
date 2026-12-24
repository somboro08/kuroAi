"""Server-side provider credential pools with bounded per-request failover.

Pools are explicit credentials owned by the platform operator. They are not a
mechanism for bypassing provider quotas or terms.
"""
from collections.abc import AsyncIterator, Awaitable, Callable
import hashlib
from itertools import count
from threading import Lock
from typing import TypeVar

from app.core.config import get_settings
from app.providers.errors import ProviderConfigurationError, ProviderRequestError
from app.services.provider_concurrency import provider_concurrency_slot

T = TypeVar("T")
_counters = {"openai": count(), "anthropic": count(), "gemini": count()}
_lock = Lock()
_FAILOVER_STATUSES = {401, 403, 429}


def get_provider_api_keys(provider: str) -> tuple[str, ...]:
    if provider not in _counters:
        raise ProviderConfigurationError("Unknown provider credential pool")
    settings = get_settings()
    pool_value = getattr(settings, f"{provider}_api_keys", "")
    keys = tuple(value.strip() for value in pool_value.split(",") if value.strip())
    if not keys:
        single_key = getattr(settings, f"{provider}_api_key", None)
        if single_key is None:
            raise ProviderConfigurationError(f"{provider.upper()}_API_KEY is not configured")
        keys = (single_key.get_secret_value(),)
    if len(keys) == 1:
        return keys
    with _lock:
        index = next(_counters[provider]) % len(keys)
    return keys[index:] + keys[:index]


def get_provider_api_key(provider: str) -> str:
    """Backward-compatible single-key accessor."""
    return get_provider_api_keys(provider)[0]


async def call_with_provider_keys(
    provider: str,
    operation: Callable[[str], Awaitable[T]],
) -> T:
    """Try the rotated pool only for auth/quota errors; preserve all other errors."""
    keys = get_provider_api_keys(provider)
    last_error: ProviderRequestError | None = None
    for index, key in enumerate(keys):
        try:
            key_fingerprint = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
            async with provider_concurrency_slot(f"{provider}:key:{key_fingerprint}"):
                return await operation(key)
        except ProviderRequestError as exc:
            if exc.status_code not in _FAILOVER_STATUSES or index == len(keys) - 1:
                raise
            last_error = exc
    if last_error is not None:
        raise last_error
    raise ProviderConfigurationError(f"No {provider.upper()} API credentials are configured")


async def stream_with_provider_keys(
    provider: str,
    operation: Callable[[str], AsyncIterator[T]],
) -> AsyncIterator[T]:
    """Fail over before first emitted event only; never restart a partial stream."""
    keys = get_provider_api_keys(provider)
    for index, key in enumerate(keys):
        emitted = False
        try:
            key_fingerprint = hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]
            async with provider_concurrency_slot(f"{provider}:key:{key_fingerprint}"):
                async for item in operation(key):
                    emitted = True
                    yield item
            return
        except ProviderRequestError as exc:
            if emitted or exc.status_code not in _FAILOVER_STATUSES or index == len(keys) - 1:
                raise
