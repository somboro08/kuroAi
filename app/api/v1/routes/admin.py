from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.dependencies import CurrentUser, DbSession, is_platform_admin, require_platform_admin
from app.models.ai_model import AIModel
from app.models.wallet import PricingRule
from app.schemas.admin import AdminAccessResponse, AdminModelCreate, AdminModelItem, AdminModelList, AdminModelUpdate, AdminPricingItem, AdminPricingList, PricingRuleUpdate
from app.services.pricing import is_pricing_configured, pricing_mode_for_model
from app.providers.errors import ProviderError
from app.providers.registry import provider_name_for_model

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


def _validate_model_capabilities(slug: str, provider: str, capabilities: dict) -> None:
    if capabilities.get("supports_vision") is True:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Vision is not implemented by the current chat schema and provider adapters")
    if capabilities.get("supports_tools") is True and provider not in {"openai", "anthropic"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Tool calling is not implemented by this provider adapter")
    if capabilities.get("supports_embeddings") is True and not (provider == "openai" and slug.startswith("text-embedding-")):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Embeddings are currently implemented only for OpenAI text-embedding models")


def _model_item(model: AIModel) -> AdminModelItem:
    return AdminModelItem(
        slug=model.slug,
        display_name=model.display_name,
        provider=model.provider,
        context_window=model.context_window,
        active=model.active,
        supports_chat=model.supports_chat,
        supports_streaming=model.supports_streaming,
        supports_vision=model.supports_vision,
        supports_tools=model.supports_tools,
        supports_embeddings=model.supports_embeddings,
    )


def _validate_model_provider(slug: str, provider: str) -> None:
    try:
        resolved = provider_name_for_model(slug)
    except ProviderError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Model identifier is not supported by the current provider adapters") from exc
    if resolved != provider:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=f"Model identifier does not match provider '{provider}'")


@router.get("/models", response_model=AdminModelList, summary="List all catalog models")
def list_admin_models(user: CurrentUser, db: DbSession) -> AdminModelList:
    require_platform_admin(user)
    models = db.scalars(select(AIModel).order_by(AIModel.provider, AIModel.slug)).all()
    return AdminModelList(items=[_model_item(model) for model in models])


@router.post("/models", response_model=AdminModelItem, status_code=status.HTTP_201_CREATED, summary="Add a supported model to the catalog")
def create_admin_model(data: AdminModelCreate, user: CurrentUser, db: DbSession) -> AdminModelItem:
    require_platform_admin(user)
    _validate_model_provider(data.slug, data.provider)
    _validate_model_capabilities(data.slug, data.provider, data.model_dump())
    if data.active and data.supports_chat is not True and data.supports_embeddings is not True:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="A model must have verified Chat or Embeddings support before it can be activated")
    if db.get(AIModel, data.slug) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="A model with this identifier already exists")
    model = AIModel(
        slug=data.slug,
        display_name=data.display_name.strip(),
        provider=data.provider,
        context_window=data.context_window,
        input_price=0,
        output_price=0,
        active=data.active,
        supports_chat=data.supports_chat,
        supports_streaming=data.supports_streaming,
        supports_vision=data.supports_vision,
        supports_tools=data.supports_tools,
        supports_embeddings=data.supports_embeddings,
    )
    db.add(model)
    db.commit()
    db.refresh(model)
    return _model_item(model)


@router.patch("/models/{model_slug}", response_model=AdminModelItem, summary="Update catalog metadata or availability")
def update_admin_model(model_slug: str, data: AdminModelUpdate, user: CurrentUser, db: DbSession) -> AdminModelItem:
    require_platform_admin(user)
    model = db.get(AIModel, model_slug)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Model not found in the catalog")
    changes = data.model_dump(exclude_unset=True)
    _validate_model_capabilities(model.slug, model.provider, changes)
    final_active = changes.get("active", model.active)
    final_chat = changes.get("supports_chat", model.supports_chat)
    final_embeddings = changes.get("supports_embeddings", model.supports_embeddings)
    if final_active and final_chat is not True and final_embeddings is not True:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Verify Chat or Embeddings support before activating this model")
    if not changes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No model changes supplied")
    for field, value in changes.items():
        if field == "display_name" and value is not None:
            value = value.strip()
        setattr(model, field, value)
    db.commit()
    db.refresh(model)
    return _model_item(model)
