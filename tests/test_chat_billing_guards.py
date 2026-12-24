import asyncio
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.auth import User
from app.models.base import Base
from app.models.wallet import PricingRule
from app.schemas.chat import ChatCompletionRequest
from app.services.chat import create_chat_completion, stream_chat_completion
from app.services.wallet import actual_chat_cost, estimate_chat_cost, require_pricing_rule


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_chat_requires_project_for_billing_and_usage_attribution():
    engine = make_db()
    with Session(engine) as db:
        user = User(fullname="API user", email="chat-user@example.test", password_hash="unused")
        db.add(user)
        db.commit()
        request = ChatCompletionRequest(model="gpt-5", messages=[{"role": "user", "content": "Hello"}])

        with pytest.raises(HTTPException) as non_stream_error:
            asyncio.run(create_chat_completion(db, user, request))
        assert non_stream_error.value.status_code == 422

        with pytest.raises(HTTPException) as stream_error:
            asyncio.run(stream_chat_completion(db, user, request))
        assert stream_error.value.status_code == 422


def test_zero_or_missing_pricing_is_not_treated_as_free_usage():
    engine = make_db()
    with Session(engine) as db:
        db.add(PricingRule(model_slug="gpt-5", provider="openai", input_fcfa_per_million=Decimal("0"), output_fcfa_per_million=Decimal("0"), active=True))
        db.commit()

        with pytest.raises(HTTPException) as error:
            require_pricing_rule(db, "gpt-5", "openai")
        assert error.value.status_code == 503
        with pytest.raises(HTTPException):
            estimate_chat_cost(db, "missing-model", "openai", ["hello"], 100)
        with pytest.raises(HTTPException):
            actual_chat_cost(db, "gpt-5", "openai", 10, 10)
