"""Distributed fixed-window limits for gateway traffic."""
from time import time
from uuid import UUID

from fastapi import HTTPException, status
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import RequestPrincipal
from app.core.config import get_settings
from app.core.redis import get_redis
from app.models.auth import Organization, Project

_INCREMENT_SCRIPT = """
local ttl = tonumber(ARGV[#KEYS + 1])
local exceeded = 0
for i = 1, #KEYS do
  local count = redis.call('INCR', KEYS[i])
  if count == 1 then redis.call('EXPIRE', KEYS[i], ttl) end
  if count > tonumber(ARGV[i]) then exceeded = 1 end
end
return exceeded
"""


async def enforce_request_limits(principal: RequestPrincipal, project_id: UUID | None = None, db: Session | None = None) -> None:
    settings = get_settings()
    if not settings.rate_limit_enabled:
        return

    now = int(time())
    window = max(1, settings.rate_limit_window_seconds)
    window_id = now // window
    keys = [f"kuroai:rl:global:{window_id}", f"kuroai:rl:user:{principal.user.id}:{window_id}"]
    limits = [settings.rate_limit_global_per_window, settings.rate_limit_user_per_window]
    effective_project = project_id or principal.project_id
    if effective_project is not None and db is not None:
        organization_id = db.scalar(
            select(Organization.id)
            .join(Project, Project.organization_id == Organization.id)
            .where(Project.id == effective_project)
        )
        if organization_id is not None:
            keys.append(f"kuroai:rl:organization:{organization_id}:{window_id}")
            limits.append(settings.rate_limit_organization_per_window)
    if effective_project is not None:
        keys.append(f"kuroai:rl:project:{effective_project}:{window_id}")
        limits.append(settings.rate_limit_project_per_window)
    if principal.api_key is not None:
        keys.append(f"kuroai:rl:key:{principal.api_key.id}:{window_id}")
        limits.append(settings.rate_limit_api_key_per_window)

    try:
        exceeded = await get_redis().eval(_INCREMENT_SCRIPT, len(keys), *keys, *limits, window)
    except RedisError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Rate limiting is temporarily unavailable; retry shortly",
            headers={"Retry-After": str(window)},
        ) from exc

    if exceeded:
        retry_after = window - (now % window)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Request rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
