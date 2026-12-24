from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models.ai_model import AIModel
from app.models.wallet import PricingRule


def list_active_models(db: Session) -> list[AIModel]:
    return list(db.scalars(select(AIModel).where(AIModel.active.is_(True)).order_by(AIModel.provider, AIModel.slug)).all())


def list_active_models_with_pricing_status(db: Session) -> list[tuple[AIModel, bool]]:
    """Return active catalog models with the same pricing readiness rule used by billing."""
    models = list_active_models(db)
    if not models:
        return []

    configured = set(db.execute(
        select(PricingRule.model_slug, PricingRule.provider).where(
            PricingRule.active.is_(True),
            PricingRule.input_fcfa_per_million > 0,
            PricingRule.output_fcfa_per_million > 0,
            PricingRule.model_slug.in_([model.slug for model in models]),
        )
    ).all())
    return [(model, (model.slug, model.provider) in configured) for model in models]
