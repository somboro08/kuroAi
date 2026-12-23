from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.auth import Organization, User
from app.models.base import Base
from app.models.wallet import Transaction, Wallet
from app.services.wallet import handle_mobile_money_webhook, initiate_mobile_money, summarize_wallet


def database():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    return engine


def owner_and_organization(db: Session):
    user = User(fullname="Wallet owner", email="wallet@example.test", password_hash="unused")
    db.add(user)
    db.commit()
    organization = Organization(name="Wallet workspace", owner_id=user.id)
    db.add(organization)
    db.commit()
    return user, organization


def test_mobile_money_webhook_credits_pending_deposit_only_once():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        pending = initiate_mobile_money(db, organization.id, "mtn", Decimal("2500"), "+22900000000")

        first = handle_mobile_money_webhook(db, pending.reference, "success", {"provider_event": "evt_1"})
        second = handle_mobile_money_webhook(db, pending.reference, "success", {"provider_event": "evt_1"})

        wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization.id))
        assert first.status == "success"
        assert second.status == "success"
        assert wallet.balance_fcfa == Decimal("2500.00")
        assert db.scalar(select(Transaction).where(Transaction.reference == pending.reference)).status == "success"


def test_failed_mobile_money_deposit_does_not_change_wallet_balance():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        pending = initiate_mobile_money(db, organization.id, "moov", Decimal("3000"), "+22900000000")

        failed = handle_mobile_money_webhook(db, pending.reference, "failed", {})

        wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization.id))
        assert failed.status == "failed"
        assert wallet.balance_fcfa == Decimal("0.00")


def test_wallet_summary_aggregates_confirmed_and_pending_activity():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        pending = initiate_mobile_money(db, organization.id, "orange", Decimal("4000"), "+22900000000")
        handle_mobile_money_webhook(db, pending.reference, "success", {})
        initiate_mobile_money(db, organization.id, "mtn", Decimal("1500"), "+22900000000")

        summary = summarize_wallet(db, organization.id)

        assert Decimal(summary["balance_fcfa"]) == Decimal("4000.00")
        assert Decimal(summary["total_deposits_fcfa"]) == Decimal("4000.00")
        assert Decimal(summary["pending_deposits_fcfa"]) == Decimal("1500.00")
        assert summary["transaction_count"] == 2


def test_mobile_money_initiation_rejects_non_positive_amount():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        with pytest.raises(HTTPException) as error:
            initiate_mobile_money(db, organization.id, "mtn", Decimal("0"), "+22900000000")
        assert error.value.status_code == 422
