"""Opt-in complexity routing to catalog models with verified readiness."""
import json
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.ai_model import AIModel
from app.services.wallet import require_pricing_rule
from app.providers.errors import ProviderError
from app.providers.registry import provider_name_for_model


def classify_request(messages: list[Any], tools: list[dict[str, Any]] | None = None) -> str:
    estimated_tokens = sum(len(message.content or "") for message in messages) // 4
    if tools or estimated_tokens >= 6000 or len(messages) >= 16:
        return "complex"
    if estimated_tokens <= 1200 and len(messages) <= 6:
        return "simple"
    return "balanced"


def resolve_chat_model(
    db: Session,
    requested_model: str,
    messages: list[Any],
    tools: list[dict[str, Any]] | None = None,
    stream: bool = False,
) -> str:
    if requested_model != "auto":
        return requested_model

    settings = get_settings()
    if not settings.model_routing_enabled or not settings.model_routing_json:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Automatic model routing is not configured",
        )
    try:
        routes = json.loads(settings.model_routing_json)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Model routing configuration is invalid") from exc
    if not isinstance(routes, dict):
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Model routing configuration must be a JSON object")

    complexity = classify_request(messages, tools)
    model_slug = routes.get(complexity)
    if not isinstance(model_slug, str) or not model_slug:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"No model is configured for the '{complexity}' route")

    model = db.get(AIModel, model_slug)
    if model is None or not model.active or model.supports_chat is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"Configured '{complexity}' route is not an active, verified chat model")
    try:
        if provider_name_for_model(model.slug) != model.provider:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured route provider does not match its model identifier")
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured route has no compatible provider adapter") from exc
    if stream and model.supports_streaming is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured route does not have verified streaming support")
    if tools and model.supports_tools is not True:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Configured route does not have verified tool-calling support")
    require_pricing_rule(db, model.slug, model.provider)
    return model.slug
