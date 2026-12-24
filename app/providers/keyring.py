"""Round-robin selection across explicitly configured provider accounts."""
from itertools import count
from threading import Lock

from app.core.config import get_settings
from app.providers.errors import ProviderConfigurationError

_counters = {"openai": count(), "anthropic": count(), "gemini": count()}
_lock = Lock()


def get_provider_api_key(provider: str) -> str:
    settings = get_settings()
    pool_value = getattr(settings, f"{provider}_api_keys", "")
    keys = [value.strip() for value in pool_value.split(",") if value.strip()]
    if keys:
        with _lock:
            index = next(_counters[provider]) % len(keys)
        return keys[index]

    single_key = getattr(settings, f"{provider}_api_key", None)
    if single_key is None:
        raise ProviderConfigurationError(f"{provider.upper()}_API_KEY is not configured")
    return single_key.get_secret_value()
