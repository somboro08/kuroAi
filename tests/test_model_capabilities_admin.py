import pytest
from fastapi import HTTPException

from app.api.v1.routes.admin import _validate_model_capabilities


def test_admin_capabilities_only_allow_implemented_provider_features():
    _validate_model_capabilities("gpt-5", "openai", {"supports_tools": True})
    _validate_model_capabilities("claude-sonnet-4", "anthropic", {"supports_tools": True})
    _validate_model_capabilities("text-embedding-3-small", "openai", {"supports_embeddings": True})

    with pytest.raises(HTTPException) as vision_error:
        _validate_model_capabilities("gpt-5", "openai", {"supports_vision": True})
    assert vision_error.value.status_code == 422

    with pytest.raises(HTTPException) as gemini_tools_error:
        _validate_model_capabilities("gemini-2.5-flash", "gemini", {"supports_tools": True})
    assert gemini_tools_error.value.status_code == 422

    with pytest.raises(HTTPException) as chat_embeddings_error:
        _validate_model_capabilities("gpt-5", "openai", {"supports_embeddings": True})
    assert chat_embeddings_error.value.status_code == 422



def test_admin_can_activate_verified_embeddings_only_model(monkeypatch):
    from decimal import Decimal
    from types import SimpleNamespace
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.core import config
    from app.models.ai_model import AIModel
    from app.models.base import Base
    from app.api.v1.routes.admin import create_admin_model
    from app.schemas.admin import AdminModelCreate
    from app.models.auth import User

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        admin = User(fullname="Admin", email="admin@example.test", password_hash="unused")
        db.add(admin)
        db.commit()
        created = create_admin_model(
            AdminModelCreate(
                slug="text-embedding-3-small",
                display_name="Embedding Small",
                provider="openai",
                context_window=8191,
                active=True,
                supports_chat=False,
                supports_embeddings=True,
            ),
            admin,
            db,
        )
        assert created.active is True
        assert created.supports_chat is False
        assert created.supports_embeddings is True
