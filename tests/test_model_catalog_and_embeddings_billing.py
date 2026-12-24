from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.ai_model import AIModel
from app.models.base import Base
from app.models.wallet import PricingRule, Transaction, Wallet
from app.services.models import list_active_models_with_pricing_status
from app.services.wallet import estimate_embedding_cost


def make_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def test_catalog_pricing_status_uses_the_billing_rules_not_model_metadata():
    engine = make_db()
    with Session(engine) as db:
        db.add(AIModel(
            slug="text-embedding-3-small",
            display_name="Embedding Small",
            provider="openai",
            context_window=8191,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=True,
        ))
        db.add(PricingRule(
            model_slug="text-embedding-3-small",
            provider="openai",
            input_fcfa_per_million=Decimal("100"),
            output_fcfa_per_million=Decimal("0"),
            active=True,
        ))
        db.commit()

        models = list_active_models_with_pricing_status(db)
        assert len(models) == 1
        assert models[0][1] is False

        rule = db.scalar(
            select(PricingRule).where(PricingRule.model_slug == "text-embedding-3-small")
        )
        rule.output_fcfa_per_million = Decimal("200")
        db.commit()
        assert list_active_models_with_pricing_status(db)[0][1] is True


def test_embedding_cost_requires_an_active_positive_input_rate():
    engine = make_db()
    with Session(engine) as db:
        with pytest.raises(HTTPException) as missing:
            estimate_embedding_cost(db, "text-embedding-3-small", "openai", 100)
        assert missing.value.status_code == 503

        db.add(PricingRule(
            model_slug="text-embedding-3-small",
            provider="openai",
            input_fcfa_per_million=Decimal("0"),
            output_fcfa_per_million=Decimal("0"),
            active=True,
        ))
        db.commit()
        with pytest.raises(HTTPException) as zero:
            estimate_embedding_cost(db, "text-embedding-3-small", "openai", 100)
        assert zero.value.status_code == 503


def test_embedding_cost_uses_input_tokens_only():
    engine = make_db()
    with Session(engine) as db:
        db.add(PricingRule(
            model_slug="text-embedding-3-small",
            provider="openai",
            input_fcfa_per_million=Decimal("100"),
            output_fcfa_per_million=Decimal("0"),
            active=True,
        ))
        db.commit()
        assert estimate_embedding_cost(db, "text-embedding-3-small", "openai", 1000) == Decimal("0.1")



def test_wallet_and_transaction_columns_keep_fractional_fcfa_precision():
    assert Wallet.__table__.c.balance_fcfa.type.scale == 6
    assert Transaction.__table__.c.amount_fcfa.type.scale == 6
