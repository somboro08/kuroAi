from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.models.auth import Organization, User
from app.models.base import Base
from app.models.wallet import Transaction, Wallet
from app.services.wallet import credit_wallet, debit_wallet, handle_mobile_money_webhook, initiate_mobile_money, list_transactions, release_wallet_reservation, reserve_wallet_funds, settle_wallet_reservation, summarize_wallet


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


def test_credit_is_idempotent_and_rejects_reused_reference_with_different_amount():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        first = credit_wallet(db, organization.id, Decimal("1200"), "internal_test", "deposit-ref-1")
        repeated = credit_wallet(db, organization.id, Decimal("1200"), "internal_test", "deposit-ref-1")
        wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization.id))

        assert first.id == repeated.id
        assert wallet.balance_fcfa == Decimal("1200.00")
        with pytest.raises(HTTPException) as error:
            credit_wallet(db, organization.id, Decimal("1500"), "internal_test", "deposit-ref-1")
        assert error.value.status_code == 409


def test_transaction_listing_filters_by_type_and_status():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        pending = initiate_mobile_money(db, organization.id, "mtn", Decimal("2000"), "+22900000000")
        handle_mobile_money_webhook(db, pending.reference, "success", {})
        initiate_mobile_money(db, organization.id, "moov", Decimal("1000"), "+22900000000")

        deposits, deposit_count = list_transactions(db, organization.id, 1, 20, "deposit", None)
        pending_items, pending_count = list_transactions(db, organization.id, 1, 20, None, "pending")

        assert deposit_count == 2
        assert len(deposits) == 2
        assert pending_count == 1
        assert pending_items[0].status == "pending"



def test_wallet_reservation_reduces_available_balance_and_settles_actual_cost():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        credit_wallet(db, organization.id, Decimal("1000"), "internal_test", "reservation-funding")
        reservation = reserve_wallet_funds(
            db, organization.id, Decimal("700"), "usage-reservation-1", {"model": "test-model"}
        )

        summary = summarize_wallet(db, organization.id)
        assert reservation.status == "pending"
        assert Decimal(summary["balance_fcfa"]) == Decimal("1000.00")
        assert Decimal(summary["reserved_fcfa"]) == Decimal("700.00")
        assert Decimal(summary["available_fcfa"]) == Decimal("300.00")

        with pytest.raises(HTTPException) as error:
            reserve_wallet_funds(db, organization.id, Decimal("400"), "usage-reservation-2")
        assert error.value.status_code == 402

        settled = settle_wallet_reservation(
            db, "usage-reservation-1", Decimal("450"), {"input_tokens": 12}
        )
        summary = summarize_wallet(db, organization.id)
        assert settled.status == "settled"
        assert settled.settled_fcfa == Decimal("450.00")
        assert Decimal(summary["balance_fcfa"]) == Decimal("550.00")
        assert Decimal(summary["reserved_fcfa"]) == Decimal("0.00")
        assert Decimal(summary["available_fcfa"]) == Decimal("550.00")
        usage = db.scalar(select(Transaction).where(Transaction.reference == "usage-reservation-1"))
        assert usage is not None
        assert usage.amount_fcfa == Decimal("450.00")


def test_internal_debit_cannot_spend_reserved_wallet_funds():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        credit_wallet(db, organization.id, Decimal("1000"), "internal_test", "reservation-funding-2")
        reserve_wallet_funds(db, organization.id, Decimal("800"), "usage-reservation-3")

        with pytest.raises(HTTPException) as error:
            debit_wallet(db, organization.id, Decimal("300"), "manual-debit-1")
        assert error.value.status_code == 402

        wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization.id))
        assert wallet.balance_fcfa == Decimal("1000.00")
        assert wallet.reserved_fcfa == Decimal("800.00")


def test_wallet_reservation_is_released_after_provider_failure():
    engine = database()
    with Session(engine) as db:
        _, organization = owner_and_organization(db)
        credit_wallet(db, organization.id, Decimal("1000"), "internal_test", "reservation-funding-3")
        reserve_wallet_funds(db, organization.id, Decimal("600"), "usage-reservation-4")

        released = release_wallet_reservation(db, "usage-reservation-4", {"reason": "provider_error"})
        summary = summarize_wallet(db, organization.id)

        assert released.status == "released"
        assert Decimal(summary["balance_fcfa"]) == Decimal("1000.00")
        assert Decimal(summary["reserved_fcfa"]) == Decimal("0.00")
        assert Decimal(summary["available_fcfa"]) == Decimal("1000.00")
