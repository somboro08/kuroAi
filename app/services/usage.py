from decimal import Decimal
from math import ceil
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.auth import Organization, Project, User
from app.models.usage import UsageLog
from app.models.wallet import PricingRule
from app.schemas.usage import UsageBreakdown, UsagePageResponse, UsageSummaryResponse


def calculate_cost(rule: PricingRule | None, input_tokens: int, output_tokens: int) -> tuple[Decimal, Decimal]:
    if rule is None:
        return Decimal("0"), Decimal("0")
    provider_cost = (Decimal(input_tokens) * rule.input_fcfa_per_million / Decimal(1_000_000)) + (Decimal(output_tokens) * rule.output_fcfa_per_million / Decimal(1_000_000))
    customer_price = provider_cost * Decimal(str(get_settings().customer_price_multiplier))
    return provider_cost, customer_price


def record_usage(db: Session, *, api_key_id: UUID | None, project_id: UUID | None, model: str, provider: str, input_tokens: int, output_tokens: int, latency_ms: int, status: str) -> UsageLog:
    rule = db.scalar(select(PricingRule).where(PricingRule.model_slug == model, PricingRule.provider == provider, PricingRule.active.is_(True)))
    provider_cost, customer_price = calculate_cost(rule, input_tokens, output_tokens)
    log = UsageLog(api_key_id=api_key_id, project_id=project_id, model=model, provider=provider, input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=input_tokens + output_tokens, latency_ms=latency_ms, provider_cost=provider_cost, customer_price=customer_price, status=status)
    db.add(log)
    db.commit()
    db.refresh(log)
    return log


def _owned_usage_query(user: User):
    return select(UsageLog).join(Project, UsageLog.project_id == Project.id).join(Organization, Project.organization_id == Organization.id).where(Organization.owner_id == user.id)


def list_usage(db: Session, user: User, page: int, page_size: int, project_id: UUID | None = None) -> UsagePageResponse:
    query = _owned_usage_query(user)
    if project_id is not None:
        query = query.where(UsageLog.project_id == project_id)
    query = query.order_by(UsageLog.created_at.desc())
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all())
    return UsagePageResponse(items=items, page=page, page_size=page_size, total=total, pages=ceil(total / page_size) if total else 0)


def _breakdown(logs: list[UsageLog]) -> UsageBreakdown:
    count = len(logs)
    return UsageBreakdown(request_count=count, total_tokens=sum(log.total_tokens for log in logs), provider_cost=sum((log.provider_cost for log in logs), Decimal("0")), customer_price=sum((log.customer_price for log in logs), Decimal("0")), average_latency_ms=(sum(log.latency_ms for log in logs) / count if count else 0))


def summarize_usage(db: Session, user: User, project_id: UUID | None = None) -> UsageSummaryResponse:
    query = _owned_usage_query(user)
    if project_id is not None:
        query = query.where(UsageLog.project_id == project_id)
    logs = list(db.scalars(query).all())
    summary = _breakdown(logs)
    by_model = {model: _breakdown([log for log in logs if log.model == model]) for model in {log.model for log in logs}}
    by_provider = {provider: _breakdown([log for log in logs if log.provider == provider]) for provider in {log.provider for log in logs}}
    return UsageSummaryResponse(**summary.model_dump(), by_model=by_model, by_provider=by_provider)
