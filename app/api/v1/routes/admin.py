from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DbSession, is_platform_admin, require_platform_admin
from app.models.ai_model import AIModel
from app.models.wallet import PricingRule
from app.schemas.admin import AdminAccessResponse, AdminPricingItem, AdminPricingList, PricingRuleUpdate
from app.services.pricing import is_pricing_configured, pricing_mode_for_model

router = APIRouter(prefix="/admin", tags=["platform administration"])


def _pricing_item(model: AIModel, rule: PricingRule | None) -> AdminPricingItem:
    return AdminPricingItem(
        model_slug=model.slug,
        display_name=model.display_name,
        provider=model.provider,
        model_active=model.active,
        billing_mode=pricing_mode_for_model(model.slug),
        input_fcfa_per_million=rule.input_fcfa_per_million if rule else None,
        output_fcfa_per_million=rule.output_fcfa_per_million if rule else None,
        rule_active=rule.active if rule else False,
        pricing_configured=is_pricing_configured(model.slug, rule),
    )


@router.get("/access", response_model=AdminAccessResponse, summary="Check platform administrator access")
def admin_access(user: CurrentUser) -> AdminAccessResponse:
    return AdminAccessResponse(is_admin=is_platform_admin(user))


@router.get("/pricing", response_model=AdminPricingList, summary="List model pricing rules")
def list_pricing(user: CurrentUser, db: DbSession) -> AdminPricingList:
    require_platform_admin(user)
    rows = db.execute(
        select(AIModel, PricingRule)
        .outerjoin(
            PricingRule,
            (PricingRule.model_slug == AIModel.slug) & (PricingRule.provider == AIModel.provider),
        )
        .order_by(AIModel.provider, AIModel.slug)
    ).all()
    return AdminPricingList(items=[_pricing_item(model, rule) for model, rule in rows])


@router.put("/pricing/{model_slug}", response_model=AdminPricingItem, summary="Create or update a model pricing rule")
def update_pricing(model_slug: str, data: PricingRuleUpdate, user: CurrentUser, db: DbSession) -> AdminPricingItem:
    require_platform_admin(user)
    model = db.get(AIModel, model_slug)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found in the catalog")

    rule = db.scalar(
        select(PricingRule).where(
            PricingRule.model_slug == model.slug,
            PricingRule.provider == model.provider,
        )
    )
    if rule is None:
        rule = PricingRule(
            model_slug=model.slug,
            provider=model.provider,
            input_fcfa_per_million=data.input_fcfa_per_million,
            output_fcfa_per_million=data.output_fcfa_per_million,
            active=data.active,
        )
        db.add(rule)
    else:
        rule.input_fcfa_per_million = data.input_fcfa_per_million
        rule.output_fcfa_per_million = data.output_fcfa_per_million
        rule.active = data.active

    db.commit()
    db.refresh(rule)
    return _pricing_item(model, rule)
