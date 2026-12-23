from math import ceil
from uuid import UUID
from fastapi import APIRouter, Query
from app.api.dependencies import CurrentPrincipal, CurrentUser, DbSession
from app.schemas.wallet import MobileMoneyInitiateRequest, MobileMoneyInitiateResponse, MobileMoneyWebhookRequest, TransactionPageResponse, WalletDebitRequest, WalletResponse
from app.services.wallet import credit_wallet, debit_wallet, get_or_create_wallet, handle_mobile_money_webhook, initiate_mobile_money, list_transactions, resolve_organization

router = APIRouter(prefix="/wallet", tags=["wallet"])

@router.get("", response_model=WalletResponse, summary="Get the organization wallet")
def get_wallet(principal: CurrentPrincipal, db: DbSession, organization_id: UUID | None = None) -> WalletResponse:
    organization = resolve_organization(db, principal.user, principal.project_id, organization_id)
    return get_or_create_wallet(db, organization.id)

@router.get("/transactions", response_model=TransactionPageResponse, summary="List wallet transactions")
def transactions(principal: CurrentPrincipal, db: DbSession, page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=100), organization_id: UUID | None = None) -> TransactionPageResponse:
    organization = resolve_organization(db, principal.user, principal.project_id, organization_id)
    items, total = list_transactions(db, organization.id, page, page_size)
    return TransactionPageResponse(items=items, page=page, page_size=page_size, total=total, pages=ceil(total / page_size) if total else 0)

@router.post("/debit", response_model=WalletResponse, summary="Debit the wallet internally")
def debit(data: WalletDebitRequest, user: CurrentUser, db: DbSession) -> WalletResponse:
    organization = resolve_organization(db, user)
    debit_wallet(db, organization.id, data.amount_fcfa, data.reference, data.metadata)
    return get_or_create_wallet(db, organization.id)

@router.post("/mobile-money/initiate", response_model=MobileMoneyInitiateResponse, status_code=202, summary="Prepare a mobile money deposit")
def initiate(data: MobileMoneyInitiateRequest, principal: CurrentPrincipal, db: DbSession, organization_id: UUID | None = None) -> MobileMoneyInitiateResponse:
    organization = resolve_organization(db, principal.user, principal.project_id, organization_id)
    transaction = initiate_mobile_money(db, organization.id, data.provider, data.amount_fcfa, data.phone_number)
    return MobileMoneyInitiateResponse(reference=transaction.reference, provider=transaction.provider, amount_fcfa=transaction.amount_fcfa, status=transaction.status)

@router.post("/mobile-money/webhook", response_model=MobileMoneyInitiateResponse, summary="Receive a mobile money webhook")
def webhook(data: MobileMoneyWebhookRequest, db: DbSession) -> MobileMoneyInitiateResponse:
    transaction = handle_mobile_money_webhook(db, data.reference, data.status, data.metadata)
    return MobileMoneyInitiateResponse(reference=transaction.reference, provider=transaction.provider, amount_fcfa=transaction.amount_fcfa, status=transaction.status)
