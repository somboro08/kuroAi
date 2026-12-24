"""Explicit, prevalidated non-streaming provider failover targets."""
import json

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai_model import AIModel
from app.services.wallet import require_pricing_rule
from app.providers.errors import ProviderError
from app.providers.registry import provider_name_for_model


def resolve_fallback_model(
    db: Session,
    primary_slug: str,
    tools: list[dict] | None = None,
    stream: bool = False,
) -> str | None:
    raw = get_settings().model_fallbacks_json
    if not raw:
        return None
    try:
        mapping = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Model fallback configuration is invalid") from exc
    if not isinstance(mapping, dict):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Model fallback configuration must be a JSON object")
    fallback_slug = mapping.get(primary_slug)
    if fallback_slug is None:
        return None
    if not isinstance(fallback_slug, str) or not fallback_slug or fallback_slug == primary_slug:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured model fallback is invalid")

    model = db.get(AIModel, fallback_slug)
    if model is None or not model.active or model.supports_chat is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback is not an active, verified chat model")
    try:
        if provider_name_for_model(model.slug) != model.provider:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback provider does not match its model identifier")
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback has no compatible provider adapter") from exc
    if stream and model.supports_streaming is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback does not have verified streaming support")
    if tools and model.supports_tools is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured fallback does not have verified tool-calling support")
    require_pricing_rule(db, model.slug, model.provider)
    return model.slug
