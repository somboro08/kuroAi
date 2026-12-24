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


def record_usage(db: Session, *, api_key_id: UUID | None, project_id: UUID | None, model: str, provider: str, input_tokens: int, output_tokens: int, latency_ms: int, status: str, agent_task_id: UUID | None = None, tool_calls_count: int = 0, cache_hit: bool = False) -> UsageLog:
    rule = db.scalar(select(PricingRule).where(PricingRule.model_slug == model, PricingRule.provider == provider, PricingRule.active.is_(True)))
    provider_cost, customer_price = calculate_cost(rule, input_tokens, output_tokens)
    if cache_hit:
        provider_cost = Decimal("0")
        customer_price = Decimal("0")
    log = UsageLog(api_key_id=api_key_id, project_id=project_id, model=model, provider=provider, input_tokens=input_tokens, output_tokens=output_tokens, total_tokens=input_tokens + output_tokens, latency_ms=latency_ms, provider_cost=provider_cost, customer_price=customer_price, status=status, agent_task_id=agent_task_id, tool_calls_count=tool_calls_count, cache_hit=cache_hit)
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


def _breakdown_from_row(row) -> UsageBreakdown:
    return UsageBreakdown(
        request_count=row.request_count or 0,
        total_tokens=row.total_tokens or 0,
        provider_cost=row.provider_cost or Decimal("0"),
        customer_price=row.customer_price or Decimal("0"),
        average_latency_ms=float(row.average_latency_ms or 0),
    )


def summarize_usage(db: Session, user: User, project_id: UUID | None = None) -> UsageSummaryResponse:
    query = _owned_usage_query(user)
    if project_id is not None:
        query = query.where(UsageLog.project_id == project_id)
    usage = query.subquery()
    metrics = (
        func.count().label("request_count"),
        func.coalesce(func.sum(usage.c.total_tokens), 0).label("total_tokens"),
        func.coalesce(func.sum(usage.c.provider_cost), 0).label("provider_cost"),
        func.coalesce(func.sum(usage.c.customer_price), 0).label("customer_price"),
        func.coalesce(func.avg(usage.c.latency_ms), 0).label("average_latency_ms"),
    )
    totals = _breakdown_from_row(db.execute(select(*metrics).select_from(usage)).one())

    model_rows = db.execute(
        select(usage.c.model, *metrics).select_from(usage).group_by(usage.c.model)
    )
    provider_rows = db.execute(
        select(usage.c.provider, *metrics).select_from(usage).group_by(usage.c.provider)
    )
    by_model = {row.model: _breakdown_from_row(row) for row in model_rows}
    by_provider = {row.provider: _breakdown_from_row(row) for row in provider_rows}
    return UsageSummaryResponse(**totals.model_dump(), by_model=by_model, by_provider=by_provider)
