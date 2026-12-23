from decimal import Decimal

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models.auth import Organization, Project, User
from app.models.base import Base
from app.models.usage import UsageLog
from app.services.usage import list_usage


def test_usage_project_filter_only_returns_owned_project_logs():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        owner = User(fullname="Owner", email="owner@example.test", password_hash="unused")
        other_owner = User(fullname="Other", email="other@example.test", password_hash="unused")
        db.add_all([owner, other_owner])
        db.flush()
        owner_org = Organization(name="Owner org", owner_id=owner.id)
        other_org = Organization(name="Other org", owner_id=other_owner.id)
        db.add_all([owner_org, other_org])
        db.flush()
        first_project = Project(organization_id=owner_org.id, name="First")
        second_project = Project(organization_id=owner_org.id, name="Second")
        foreign_project = Project(organization_id=other_org.id, name="Foreign")
        db.add_all([first_project, second_project, foreign_project])
        db.flush()
        db.add_all([
            UsageLog(project_id=first_project.id, model="gpt-5", provider="openai", input_tokens=1, output_tokens=1, total_tokens=2, latency_ms=10, provider_cost=Decimal("0"), customer_price=Decimal("0"), status="success"),
            UsageLog(project_id=second_project.id, model="gpt-5", provider="openai", input_tokens=2, output_tokens=1, total_tokens=3, latency_ms=15, provider_cost=Decimal("0"), customer_price=Decimal("0"), status="success"),
            UsageLog(project_id=foreign_project.id, model="gpt-5", provider="openai", input_tokens=3, output_tokens=1, total_tokens=4, latency_ms=20, provider_cost=Decimal("0"), customer_price=Decimal("0"), status="success"),
        ])
        db.commit()

        first = list_usage(db, owner, page=1, page_size=10, project_id=first_project.id)
        foreign = list_usage(db, owner, page=1, page_size=10, project_id=foreign_project.id)

        assert first.total == 1
        assert first.items[0].project_id == first_project.id
        assert foreign.total == 0
