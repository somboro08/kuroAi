from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.base import Base
from app.models.usage import UsageLog
from app.models.wallet import PricingRule
from app.services.usage import record_usage


def test_cached_usage_is_recorded_without_provider_or_customer_cost():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(PricingRule(
            model_slug="gpt-5",
            provider="openai",
            input_fcfa_per_million=Decimal("100"),
            output_fcfa_per_million=Decimal("200"),
            active=True,
        ))
        db.commit()

        usage = record_usage(
            db,
            api_key_id=None,
            project_id=None,
            model="gpt-5",
            provider="openai",
            input_tokens=1000,
            output_tokens=100,
            latency_ms=0,
            status="success",
            cache_hit=True,
        )
        saved = db.get(UsageLog, usage.id)
        assert saved.cache_hit is True
        assert saved.provider_cost == Decimal("0")
        assert saved.customer_price == Decimal("0")
