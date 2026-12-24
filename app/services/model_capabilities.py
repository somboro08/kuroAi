"""Strict catalog readiness checks shared by all model request paths."""
from typing import Literal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.ai_model import AIModel

Capability = Literal[
    "supports_chat",
    "supports_streaming",
    "supports_vision",
    "supports_tools",
    "supports_embeddings",
]


def require_active_catalog_model(db: Session, model_slug: str) -> AIModel:
    model = db.get(AIModel, model_slug)
    if model is None or not model.active:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Model is not active in the catalog",
        )
    return model


def require_model_capability(model: AIModel, capability: Capability) -> None:
    if getattr(model, capability) is not True:
        label = capability.removeprefix("supports_").replace("_", " ")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{label.capitalize()} support is not verified for this model in the catalog",
        )
