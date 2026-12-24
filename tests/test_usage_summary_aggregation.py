from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.models.usage import UsageLog
from app.services.usage import summarize_usage


def test_usage_summary_aggregates_totals_by_model_and_provider_for_owner_only():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(fullname="Owner", email="summary-owner@example.test", password_hash="unused")
        outsider = User(fullname="Outsider", email="summary-outsider@example.test", password_hash="unused")
        db.add_all([owner, outsider])
        db.flush()
        organization = Organization(name="Owner org", owner_id=owner.id)
        outsider_org = Organization(name="Outsider org", owner_id=outsider.id)
        db.add_all([organization, outsider_org])
        db.flush()
        project = Project(organization_id=organization.id, name="Main project")
        outsider_project = Project(organization_id=outsider_org.id, name="Private project")
        db.add_all([project, outsider_project])
        db.flush()
        db.add_all([
            UsageLog(project_id=project.id, model="model-a", provider="openai", input_tokens=10, output_tokens=5, total_tokens=15, latency_ms=100, provider_cost=Decimal("2.00"), customer_price=Decimal("2.40"), status="success"),
            UsageLog(project_id=project.id, model="model-b", provider="gemini", input_tokens=20, output_tokens=10, total_tokens=30, latency_ms=200, provider_cost=Decimal("3.00"), customer_price=Decimal("3.60"), status="success"),
            UsageLog(project_id=outsider_project.id, model="private-model", provider="private", input_tokens=99, output_tokens=99, total_tokens=198, latency_ms=999, provider_cost=Decimal("99.00"), customer_price=Decimal("99.00"), status="success"),
        ])
        db.commit()

        summary = summarize_usage(db, owner)

        assert summary.request_count == 2
        assert summary.total_tokens == 45
        assert summary.provider_cost == Decimal("5.00")
        assert summary.customer_price == Decimal("6.00")
        assert summary.average_latency_ms == 150
        assert summary.by_model["model-a"].request_count == 1
        assert summary.by_provider["gemini"].total_tokens == 30
        assert "private-model" not in summary.by_model
