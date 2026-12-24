from decimal import Decimal
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.api.v1.routes.admin import list_pricing, update_pricing
from app.core import config
from app.models.ai_model import AIModel
from app.models.auth import User
from app.models.base import Base
from app.schemas.admin import PricingRuleUpdate


def database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def user(email: str) -> User:
    return User(fullname="Platform operator", email=email, password_hash="unused")


def test_admin_allowlist_is_case_insensitive_and_closed_when_empty(monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="ADMIN@example.test, ops@example.test"))
    from app.api.dependencies import is_platform_admin

    assert is_platform_admin(user("admin@example.test"))
    assert is_platform_admin(user("OPS@example.test"))
    assert not is_platform_admin(user("ordinary@example.test"))

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails=""))
    assert not is_platform_admin(user("admin@example.test"))


def test_non_admin_cannot_read_or_change_pricing(monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        model = AIModel(
            slug="gpt-5",
            display_name="GPT 5",
            provider="openai",
            context_window=100000,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=True,
        )
        db.add(model)
        db.commit()

        with pytest.raises(HTTPException) as read_error:
            list_pricing(user("customer@example.test"), db)
        assert read_error.value.status_code == 403

        with pytest.raises(HTTPException) as write_error:
            update_pricing(
                "gpt-5",
                PricingRuleUpdate(input_fcfa_per_million=Decimal("100"), output_fcfa_per_million=Decimal("200")),
                user("customer@example.test"),
                db,
            )
        assert write_error.value.status_code == 403


def test_admin_can_create_and_update_model_pricing(monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        db.add(AIModel(
            slug="gpt-5",
            display_name="GPT 5",
            provider="openai",
            context_window=100000,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=True,
        ))
        db.commit()

        first = update_pricing(
            "gpt-5",
            PricingRuleUpdate(input_fcfa_per_million=Decimal("125.5"), output_fcfa_per_million=Decimal("350"), active=True),
            user("admin@example.test"),
            db,
        )
        assert first.pricing_configured is True
        assert first.provider == "openai"
        assert first.input_fcfa_per_million == Decimal("125.500000")

        listing = list_pricing(user("admin@example.test"), db)
        assert len(listing.items) == 1
        assert listing.items[0].pricing_configured is True

        second = update_pricing(
            "gpt-5",
            PricingRuleUpdate(input_fcfa_per_million=Decimal("0"), output_fcfa_per_million=Decimal("0"), active=True),
            user("admin@example.test"),
            db,
        )
        assert second.pricing_configured is False


def test_admin_cannot_create_pricing_for_unknown_model(monkeypatch):
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        with pytest.raises(HTTPException) as error:
            update_pricing(
                "unknown-model",
                PricingRuleUpdate(input_fcfa_per_million=Decimal("10"), output_fcfa_per_million=Decimal("20")),
                user("admin@example.test"),
                db,
            )
        assert error.value.status_code == 404


def test_embedding_pricing_requires_input_only_and_catalog_agrees(monkeypatch):
    from app.services.models import list_active_models_with_pricing_status

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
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
        db.commit()

        saved = update_pricing(
            "text-embedding-3-small",
            PricingRuleUpdate(input_fcfa_per_million=Decimal("25"), output_fcfa_per_million=Decimal("0"), active=True),
            user("admin@example.test"),
            db,
        )
        assert saved.billing_mode == "embedding"
        assert saved.pricing_configured is True

        listed = list_pricing(user("admin@example.test"), db)
        assert listed.items[0].pricing_configured is True

        catalog = list_active_models_with_pricing_status(db)
        assert len(catalog) == 1
        assert catalog[0][1] is True


def test_pricing_readiness_matches_chat_and_embedding_billing_rules():
    from app.models.wallet import PricingRule
    from app.services.pricing import is_pricing_configured

    chat_rule = PricingRule(
        model_slug="gpt-5",
        provider="openai",
        input_fcfa_per_million=Decimal("100"),
        output_fcfa_per_million=Decimal("0"),
        active=True,
    )
    embedding_rule = PricingRule(
        model_slug="text-embedding-3-small",
        provider="openai",
        input_fcfa_per_million=Decimal("25"),
        output_fcfa_per_million=Decimal("0"),
        active=True,
    )
    assert is_pricing_configured("gpt-5", chat_rule) is False
    assert is_pricing_configured("text-embedding-3-small", embedding_rule) is True
    embedding_rule.active = False
    assert is_pricing_configured("text-embedding-3-small", embedding_rule) is False


def test_admin_can_create_list_update_and_deactivate_supported_model(monkeypatch):
    from app.api.v1.routes.admin import create_admin_model, list_admin_models, update_admin_model
    from app.schemas.admin import AdminModelCreate, AdminModelUpdate

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        admin = user("admin@example.test")
        created = create_admin_model(
            AdminModelCreate(
                slug="gpt-4.1-mini",
                display_name="GPT 4.1 Mini",
                provider="openai",
                context_window=100000,
                active=False,
            ),
            admin,
            db,
        )
        assert created.active is False
        assert created.supports_chat is None
        assert created.context_window == 100000

        listed = list_admin_models(admin, db)
        assert len(listed.items) == 1
        assert listed.items[0].slug == "gpt-4.1-mini"

        updated = update_admin_model(
            "gpt-4.1-mini",
            AdminModelUpdate(display_name="GPT 4.1 Mini Updated", context_window=128000, supports_chat=True, active=True),
            admin,
            db,
        )
        assert updated.display_name == "GPT 4.1 Mini Updated"
        assert updated.context_window == 128000
        assert updated.supports_chat is True
        assert updated.active is True

        disabled = update_admin_model("gpt-4.1-mini", AdminModelUpdate(active=False), admin, db)
        assert disabled.active is False


def test_admin_model_catalog_rejects_provider_mismatch(monkeypatch):
    from app.api.v1.routes.admin import create_admin_model
    from app.schemas.admin import AdminModelCreate

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        with pytest.raises(HTTPException) as error:
            create_admin_model(
                AdminModelCreate(
                    slug="gpt-4.1-mini",
                    display_name="Wrong provider",
                    provider="anthropic",
                    context_window=100000,
                ),
                user("admin@example.test"),
                db,
            )
        assert error.value.status_code == 422


def test_non_admin_cannot_manage_model_catalog(monkeypatch):
    from app.api.v1.routes.admin import list_admin_models
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        with pytest.raises(HTTPException) as error:
            list_admin_models(user("customer@example.test"), db)
        assert error.value.status_code == 403

def test_admin_cannot_activate_model_without_verified_chat_support(monkeypatch):
    from app.api.v1.routes.admin import create_admin_model, update_admin_model
    from app.schemas.admin import AdminModelCreate, AdminModelUpdate

    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(admin_emails="admin@example.test"))
    engine = database()
    with Session(engine) as db:
        admin = user("admin@example.test")
        with pytest.raises(HTTPException) as create_error:
            create_admin_model(
                AdminModelCreate(
                    slug="gpt-4.1-mini",
                    display_name="GPT 4.1 Mini",
                    provider="openai",
                    context_window=100000,
                    active=True,
                ),
                admin,
                db,
            )
        assert create_error.value.status_code == 422

        db.add(AIModel(
            slug="gpt-4.1-mini",
            display_name="GPT 4.1 Mini",
            provider="openai",
            context_window=100000,
            input_price=Decimal("0"),
            output_price=Decimal("0"),
            active=False,
        ))
        db.commit()
        with pytest.raises(HTTPException) as update_error:
            update_admin_model("gpt-4.1-mini", AdminModelUpdate(active=True), admin, db)
        assert update_error.value.status_code == 422
