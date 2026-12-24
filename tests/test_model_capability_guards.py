from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.ai_model import AIModel
from app.models.base import Base
from app.services.model_capabilities import require_active_catalog_model, require_model_capability


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_catalog_guard_rejects_unknown_and_inactive_models():
    engine = make_db()
    with Session(engine) as db:
        with pytest.raises(HTTPException) as unknown:
            require_active_catalog_model(db, "gpt-not-listed")
        assert unknown.value.status_code == 404

        db.add(AIModel(
            slug="gpt-disabled",
            display_name="Disabled model",
            provider="openai",
            context_window=8192,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=False,
        ))
        db.commit()
        with pytest.raises(HTTPException) as inactive:
            require_active_catalog_model(db, "gpt-disabled")
        assert inactive.value.status_code == 404


def test_catalog_guard_requires_explicit_true_capability():
    engine = make_db()
    with Session(engine) as db:
        model = AIModel(
            slug="gpt-verified",
            display_name="Verified model",
            provider="openai",
            context_window=8192,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=True,
            supports_chat=True,
            supports_streaming=None,
        )
        db.add(model)
        db.commit()
        assert require_model_capability(model, "supports_chat") is None
        with pytest.raises(HTTPException) as unverified:
            require_model_capability(model, "supports_streaming")
        assert unverified.value.status_code == 400
