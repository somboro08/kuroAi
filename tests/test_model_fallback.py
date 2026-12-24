import json
from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import model_fallback
from app.models.ai_model import AIModel
from app.models.base import Base
from app.models.wallet import PricingRule
from app.services.model_fallback import resolve_fallback_model


def test_fallback_requires_active_priced_chat_model_and_verified_tools(monkeypatch):
    monkeypatch.setattr(model_fallback, "get_settings", lambda: SimpleNamespace(
        model_fallbacks_json=json.dumps({"gpt-5": "claude-sonnet-4"}),
    ))
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(AIModel(
            slug="claude-sonnet-4",
            display_name="Claude Sonnet",
            provider="anthropic",
            context_window=200000,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=True,
            supports_chat=True,
            supports_streaming=True,
            supports_tools=False,
        ))
        db.add(PricingRule(
            model_slug="claude-sonnet-4",
            provider="anthropic",
            input_fcfa_per_million=Decimal("10"),
            output_fcfa_per_million=Decimal("20"),
            active=True,
        ))
        db.commit()

        assert resolve_fallback_model(db, "gpt-5") == "claude-sonnet-4"
        with pytest.raises(HTTPException) as error:
            resolve_fallback_model(db, "gpt-5", tools=[{"type": "function"}])
        assert error.value.status_code == 503
