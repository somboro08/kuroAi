from decimal import Decimal, ROUND_UP
from datetime import datetime, timedelta, timezone
from math import ceil
from uuid import UUID, uuid4

from fastapi import HTTPException, status
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.ai_model import AIModel
from app.models.auth import Organization, Project, User
from app.models.wallet import PricingRule, Transaction, Wallet, WalletReservation
from app.services.organizations import ensure_default_organization


def resolve_organization(db: Session, user: User, project_id: UUID | None = None, organization_id: UUID | None = None) -> Organization:
    query = select(Organization).where(Organization.owner_id == user.id)
    if project_id is not None:
        query = query.join(Project, Project.organization_id == Organization.id).where(Project.id == project_id)
    if organization_id is not None:
        query = query.where(Organization.id == organization_id)
    organization = db.scalar(query.order_by(Organization.created_at.asc()))
    if organization is None and project_id is None and organization_id is None:
        organization = ensure_default_organization(db, user)
    if organization is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Organization not found")
    return organization


def get_or_create_wallet(db: Session, organization_id: UUID) -> Wallet:
    wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization_id))
    if wallet is None:
        wallet = Wallet(organization_id=organization_id)
        db.add(wallet)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization_id))
        if wallet is None:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Unable to initialize organization wallet")
        db.refresh(wallet)
    return wallet


def _locked_wallet(db: Session, organization_id: UUID) -> Wallet:
    get_or_create_wallet(db, organization_id)
    wallet = db.scalar(select(Wallet).where(Wallet.organization_id == organization_id).with_for_update())
    if wallet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")
    return wallet


def debit_wallet(db: Session, organization_id: UUID, amount_fcfa: Decimal, reference: str, metadata: dict | None = None) -> Transaction:
    if amount_fcfa <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Debit amount must be greater than zero")
    existing = db.scalar(select(Transaction).where(Transaction.reference == reference))
    if existing is not None:
        existing_wallet = db.get(Wallet, existing.wallet_id)
        if existing_wallet is None or existing_wallet.organization_id != organization_id or existing.type != "api_usage" or existing.amount_fcfa != amount_fcfa:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Transaction reference already used")
        return existing
    wallet = _locked_wallet(db, organization_id)
    existing = db.scalar(select(Transaction).where(Transaction.reference == reference))
    if existing is not None:
        if existing.wallet_id != wallet.id or existing.type != "api_usage" or existing.amount_fcfa != amount_fcfa:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Transaction reference already used")
        return existing
    if wallet.balance_fcfa - wallet.reserved_fcfa < amount_fcfa:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient available wallet balance")
    wallet.balance_fcfa -= amount_fcfa
    transaction = Transaction(wallet_id=wallet.id, type="api_usage", provider="internal", amount_fcfa=amount_fcfa, reference=reference, status="success", metadata_json=metadata or {})
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def reserve_wallet_funds(
    db: Session,
    organization_id: UUID,
    amount_fcfa: Decimal,
    reference: str,
    metadata: dict | None = None,
) -> WalletReservation:
    """Atomically reserve spendable funds before making an upstream provider call."""
    if amount_fcfa <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Reservation amount must be greater than zero")
    amount_fcfa = amount_fcfa.quantize(Decimal("0.000001"), rounding=ROUND_UP)
    wallet = _locked_wallet(db, organization_id)
    existing = db.scalar(select(WalletReservation).where(WalletReservation.reference == reference))
    if existing is not None:
        if existing.wallet_id != wallet.id or existing.amount_fcfa != amount_fcfa or existing.status != "pending":
            db.rollback()
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Wallet reservation reference already used")
        return existing

    expired = list(db.scalars(
        select(WalletReservation)
        .where(
            WalletReservation.wallet_id == wallet.id,
            WalletReservation.status == "pending",
            WalletReservation.expires_at <= func.now(),
        )
        .with_for_update()
    ).all())
    if expired:
        released_total = sum((item.amount_fcfa for item in expired), Decimal("0"))
        wallet.reserved_fcfa = max(Decimal("0"), wallet.reserved_fcfa - released_total)
        for item in expired:
            item.status = "expired"
            item.settled_at = datetime.now(timezone.utc)

    available = wallet.balance_fcfa - wallet.reserved_fcfa
    if available < amount_fcfa:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_402_PAYMENT_REQUIRED, detail="Insufficient available wallet balance")
    wallet.reserved_fcfa += amount_fcfa
    reservation = WalletReservation(
        wallet_id=wallet.id,
        reference=reference,
        amount_fcfa=amount_fcfa,
        status="pending",
        metadata_json=metadata or {},
        expires_at=datetime.now(timezone.utc) + timedelta(hours=24),
    )
    db.add(reservation)
    db.commit()
    db.refresh(reservation)
    return reservation


def settle_wallet_reservation(
    db: Session,
    reference: str,
    actual_amount_fcfa: Decimal,
    metadata: dict | None = None,
) -> WalletReservation:
    """Release a reservation and debit the actual cost without consuming other holds."""
    if actual_amount_fcfa < 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Settlement amount cannot be negative")
    if actual_amount_fcfa > 0:
        actual_amount_fcfa = actual_amount_fcfa.quantize(Decimal("0.000001"), rounding=ROUND_UP)
    reservation = db.scalar(
        select(WalletReservation).where(WalletReservation.reference == reference)
    )
    if reservation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet reservation not found")
    wallet = db.scalar(select(Wallet).where(Wallet.id == reservation.wallet_id).with_for_update())
    if wallet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")
    reservation = db.scalar(
        select(WalletReservation).where(WalletReservation.reference == reference).with_for_update()
    )
    if reservation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet reservation not found")
    if reservation.status != "pending":
        return reservation

    wallet.reserved_fcfa = max(Decimal("0"), wallet.reserved_fcfa - reservation.amount_fcfa)
    available_after_release = max(Decimal("0"), wallet.balance_fcfa - wallet.reserved_fcfa)
    charged_amount = min(actual_amount_fcfa, available_after_release)
    if charged_amount > 0:
        wallet.balance_fcfa -= charged_amount
        db.add(Transaction(
            wallet_id=wallet.id,
            type="api_usage",
            provider="internal",
            amount_fcfa=charged_amount,
            reference=reference,
            status="success",
            metadata_json={**(reservation.metadata_json or {}), **(metadata or {})},
        ))
    reservation.settled_fcfa = charged_amount
    reservation.status = "settled"
    reservation.settled_at = datetime.now(timezone.utc)
    if actual_amount_fcfa > charged_amount:
        reservation.metadata_json = {
            **(reservation.metadata_json or {}),
            **(metadata or {}),
            "uncollected_amount_fcfa": str(actual_amount_fcfa - charged_amount),
        }
    db.commit()
    db.refresh(reservation)
    return reservation


def release_wallet_reservation(db: Session, reference: str, metadata: dict | None = None) -> WalletReservation | None:
    """Release a pending hold after an upstream failure or cancellation."""
    reservation = db.scalar(
        select(WalletReservation).where(WalletReservation.reference == reference)
    )
    if reservation is None:
        return None
    wallet = db.scalar(select(Wallet).where(Wallet.id == reservation.wallet_id).with_for_update())
    if wallet is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")
    reservation = db.scalar(
        select(WalletReservation).where(WalletReservation.reference == reference).with_for_update()
    )
    if reservation is None or reservation.status != "pending":
        return reservation
    wallet.reserved_fcfa = max(Decimal("0"), wallet.reserved_fcfa - reservation.amount_fcfa)
    reservation.status = "released"
    reservation.settled_at = datetime.now(timezone.utc)
    if metadata:
        reservation.metadata_json = {**(reservation.metadata_json or {}), **metadata}
    db.commit()
    db.refresh(reservation)
    return reservation


def credit_wallet(db: Session, organization_id: UUID, amount_fcfa: Decimal, provider: str, reference: str, metadata: dict | None = None) -> Transaction:
    if amount_fcfa <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Credit amount must be greater than zero")
    existing = db.scalar(select(Transaction).where(Transaction.reference == reference))
    if existing is not None:
        existing_wallet = db.get(Wallet, existing.wallet_id)
        if existing_wallet is None or existing_wallet.organization_id != organization_id or existing.type != "deposit" or existing.amount_fcfa != amount_fcfa or existing.provider != provider:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Transaction reference already used")
        return existing
    wallet = _locked_wallet(db, organization_id)
    existing = db.scalar(select(Transaction).where(Transaction.reference == reference))
    if existing is not None:
        if existing.wallet_id != wallet.id or existing.type != "deposit" or existing.amount_fcfa != amount_fcfa or existing.provider != provider:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Transaction reference already used")
        return existing
    wallet.balance_fcfa += amount_fcfa
    transaction = Transaction(wallet_id=wallet.id, type="deposit", provider=provider, amount_fcfa=amount_fcfa, reference=reference, status="success", metadata_json=metadata or {})
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def pricing_rule(db: Session, model_slug: str, provider: str) -> PricingRule | None:
    return db.scalar(select(PricingRule).where(PricingRule.model_slug == model_slug, PricingRule.provider == provider, PricingRule.active.is_(True)))


def require_pricing_rule(db: Session, model_slug: str, provider: str) -> PricingRule:
    rule = pricing_rule(db, model_slug, provider)
    if rule is None or rule.input_fcfa_per_million <= 0 or rule.output_fcfa_per_million <= 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"Pricing is not configured for model '{model_slug}'. Contact the workspace administrator.")
    return rule


def require_embedding_pricing_rule(db: Session, model_slug: str, provider: str) -> PricingRule:
    rule = pricing_rule(db, model_slug, provider)
    if rule is None or rule.input_fcfa_per_million <= 0:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=f"Embedding pricing is not configured for model '{model_slug}'. Contact the workspace administrator.")
    return rule


def estimate_embedding_cost(db: Session, model_slug: str, provider: str, input_tokens: int) -> Decimal:
    rule = require_embedding_pricing_rule(db, model_slug, provider)
    if input_tokens <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Embedding input must contain at least one token")
    return Decimal(input_tokens) * rule.input_fcfa_per_million / Decimal(1_000_000)


def estimate_chat_cost(db: Session, model_slug: str, provider: str, messages: list[str], max_tokens: int | None) -> Decimal:
    rule = require_pricing_rule(db, model_slug, provider)
    estimated_input = sum(len(message) for message in messages)
    estimated_output = max_tokens or 4096
    return (Decimal(estimated_input) * rule.input_fcfa_per_million + Decimal(estimated_output) * rule.output_fcfa_per_million) / Decimal(1_000_000)


def actual_chat_cost(db: Session, model_slug: str, provider: str, input_tokens: int, output_tokens: int) -> Decimal:
    rule = require_pricing_rule(db, model_slug, provider)
    return (Decimal(input_tokens) * rule.input_fcfa_per_million + Decimal(output_tokens) * rule.output_fcfa_per_million) / Decimal(1_000_000)


def summarize_wallet(db: Session, organization_id: UUID) -> dict:
    wallet = _locked_wallet(db, organization_id)
    expired = list(db.scalars(
        select(WalletReservation)
        .where(
            WalletReservation.wallet_id == wallet.id,
            WalletReservation.status == "pending",
            WalletReservation.expires_at <= func.now(),
        )
        .with_for_update()
    ).all())
    if expired:
        released_total = sum((item.amount_fcfa for item in expired), Decimal("0"))
        wallet.reserved_fcfa = max(Decimal("0"), wallet.reserved_fcfa - released_total)
        for item in expired:
            item.status = "expired"
            item.settled_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(wallet)
    totals = db.execute(
        select(
            func.coalesce(func.sum(case(( (Transaction.type == "deposit") & (Transaction.status == "success"), Transaction.amount_fcfa), else_=0)), 0).label("deposits"),
            func.coalesce(func.sum(case((Transaction.type == "api_usage", Transaction.amount_fcfa), else_=0)), 0).label("usage"),
            func.coalesce(func.sum(case(( (Transaction.type == "deposit") & (Transaction.status == "pending"), Transaction.amount_fcfa), else_=0)), 0).label("pending"),
            func.count(Transaction.id).label("transaction_count"),
        ).select_from(Transaction).where(Transaction.wallet_id == wallet.id)
    ).one()
    return {"balance_fcfa": wallet.balance_fcfa, "reserved_fcfa": wallet.reserved_fcfa, "available_fcfa": max(Decimal("0"), wallet.balance_fcfa - wallet.reserved_fcfa), "total_deposits_fcfa": totals.deposits, "total_usage_fcfa": totals.usage, "pending_deposits_fcfa": totals.pending, "transaction_count": totals.transaction_count}


def list_transactions(db: Session, organization_id: UUID, page: int, page_size: int, transaction_type: str | None = None, transaction_status: str | None = None) -> tuple[list[Transaction], int]:
    query = select(Transaction).join(Wallet).where(Wallet.organization_id == organization_id)
    if transaction_type is not None:
        query = query.where(Transaction.type == transaction_type)
    if transaction_status is not None:
        query = query.where(Transaction.status == transaction_status)
    query = query.order_by(Transaction.created_at.desc())
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    return list(db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()), total


def initiate_mobile_money(db: Session, organization_id: UUID, provider: str, amount_fcfa: Decimal, phone_number: str) -> Transaction:
    if amount_fcfa <= 0:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Deposit amount must be greater than zero")
    wallet = get_or_create_wallet(db, organization_id)
    reference = f"mm_{provider}_{uuid4().hex}"
    transaction = Transaction(wallet_id=wallet.id, type="deposit", provider=provider, amount_fcfa=amount_fcfa, reference=reference, status="pending", metadata_json={"phone_number": phone_number})
    db.add(transaction)
    db.commit()
    db.refresh(transaction)
    return transaction


def handle_mobile_money_webhook(db: Session, reference: str, webhook_status: str, metadata: dict) -> Transaction:
    transaction = db.scalar(select(Transaction).where(Transaction.reference == reference).with_for_update())
    if transaction is None or transaction.type != "deposit":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    if transaction.status != "pending":
        return transaction
    transaction.metadata_json = {**transaction.metadata_json, **metadata}
    if webhook_status == "success":
        wallet = db.scalar(select(Wallet).where(Wallet.id == transaction.wallet_id).with_for_update())
        if wallet is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")
        wallet.balance_fcfa += transaction.amount_fcfa
    transaction.status = webhook_status
    db.commit()
    db.refresh(transaction)
    return transaction
