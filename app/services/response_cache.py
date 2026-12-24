"""Project-scoped exact response cache for deterministic, explicitly opted-in calls."""
import hashlib
import json
import logging
from typing import Any
from uuid import UUID

from redis.exceptions import RedisError

from app.core.config import get_settings
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


def build_chat_cache_key(project_id: UUID, model: str, messages: list[dict[str, Any]], max_tokens: int | None) -> str:
    payload = {
        "project_id": str(project_id),
        "model": model,
        "messages": messages,
        "temperature": 0,
        "max_tokens": max_tokens,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
    return f"kuroai:cache:chat:{digest}"


async def get_cached_chat_completion(key: str) -> dict[str, Any] | None:
    try:
        cached = await get_redis().get(key)
        if not cached:
            return None
        result = json.loads(cached)
        return result if isinstance(result, dict) else None
    except (RedisError, ValueError, TypeError):
        logger.warning("Exact response cache read failed; continuing without cache")
        return None


async def set_cached_chat_completion(key: str, result: dict[str, Any]) -> None:
    try:
        ttl = max(1, get_settings().response_cache_ttl_seconds)
        await get_redis().setex(key, ttl, json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    except (RedisError, TypeError, ValueError):
        logger.warning("Exact response cache write failed; returning provider response")
