from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.services import model_routing
from app.models.ai_model import AIModel
from app.models.base import Base
from app.models.wallet import PricingRule
from app.schemas.chat import ChatMessage
from app.services.model_routing import classify_request, resolve_chat_model


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def add_model(db, slug, *, tools=False, streaming=True):
    db.add(AIModel(
        slug=slug,
        display_name=slug,
        provider="openai",
        context_window=100000,
        input_price=Decimal("1"),
        output_price=Decimal("1"),
        active=True,
        supports_chat=True,
        supports_streaming=streaming,
        supports_tools=tools,
    ))
    db.add(PricingRule(
        model_slug=slug,
        provider="openai",
        input_fcfa_per_million=Decimal("10"),
        output_fcfa_per_million=Decimal("20"),
        active=True,
    ))


def test_complexity_classifier_routes_tool_and_long_context_to_complex():
    assert classify_request([ChatMessage(role="user", content="hello")]) == "simple"
    assert classify_request([ChatMessage(role="user", content="x" * 30000)]) == "complex"
    assert classify_request([ChatMessage(role="user", content="hello")], [{"type": "function"}]) == "complex"


def test_auto_routing_selects_only_active_priced_capable_model(monkeypatch):
    monkeypatch.setattr(model_routing, "get_settings", lambda: SimpleNamespace(
        model_routing_enabled=True,
        model_routing_json='{"simple":"gpt-5-mini","balanced":"gpt-5","complex":"gpt-5-tools"}',
    ))
    engine = make_db()
    with Session(engine) as db:
        add_model(db, "gpt-5-mini")
        add_model(db, "gpt-5")
        add_model(db, "gpt-5-tools", tools=True)
        db.commit()
        message = [ChatMessage(role="user", content="hello")]
        assert resolve_chat_model(db, "auto", message) == "gpt-5-mini"
        assert resolve_chat_model(db, "auto", message, tools=[{"type": "function"}]) == "gpt-5-tools"


def test_auto_routing_rejects_unverified_tools(monkeypatch):
    monkeypatch.setattr(model_routing, "get_settings", lambda: SimpleNamespace(
        model_routing_enabled=True,
        model_routing_json='{"simple":"gpt-5-mini","balanced":"gpt-5","complex":"gpt-5"}',
    ))
    engine = make_db()
    with Session(engine) as db:
        add_model(db, "gpt-5")
        db.commit()
        with pytest.raises(HTTPException) as error:
            resolve_chat_model(db, "auto", [ChatMessage(role="user", content="hello")], tools=[{"type": "function"}])
        assert error.value.status_code == 503
