from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.ai_model import AIModel
from app.models.wallet import PricingRule
from app.services.pricing import is_pricing_configured


def list_active_models(db: Session) -> list[AIModel]:
    return list(db.scalars(select(AIModel).where(AIModel.active.is_(True)).order_by(AIModel.provider, AIModel.slug)).all())


def list_active_models_with_pricing_status(db: Session) -> list[tuple[AIModel, bool]]:
    """Return active catalog models with the same pricing readiness rule used by billing."""
    models = list_active_models(db)
    if not models:
        return []

    rules = db.scalars(
        select(PricingRule).where(
            PricingRule.active.is_(True),
            PricingRule.input_fcfa_per_million > 0,
            PricingRule.model_slug.in_([model.slug for model in models]),
        )
    ).all()
    by_key = {(rule.model_slug, rule.provider): rule for rule in rules}
    return [(model, is_pricing_configured(model.slug, by_key.get((model.slug, model.provider)))) for model in models]
