from datetime import datetime
from decimal import Decimal
from uuid import UUID
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class WalletResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    organization_id: UUID
    balance_fcfa: Decimal
    reserved_fcfa: Decimal
    available_fcfa: Decimal
    currency: str
    created_at: datetime

class WalletActivitySummary(BaseModel):
    balance_fcfa: Decimal
    reserved_fcfa: Decimal
    available_fcfa: Decimal
    total_deposits_fcfa: Decimal
    total_usage_fcfa: Decimal
    pending_deposits_fcfa: Decimal
    transaction_count: int

class TransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)
    id: UUID
    wallet_id: UUID
    type: str
    provider: str
    amount_fcfa: Decimal
    reference: str
    status: str
    metadata: dict = Field(validation_alias="metadata_json", serialization_alias="metadata")
    created_at: datetime

class TransactionPageResponse(BaseModel):
    items: list[TransactionResponse]
    page: int
    page_size: int
    total: int
    pages: int

class WalletDebitRequest(BaseModel):
    amount_fcfa: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    reference: str = Field(min_length=1, max_length=150)
    metadata: dict = Field(default_factory=dict)

class MobileMoneyInitiateRequest(BaseModel):
    provider: Literal["mtn", "moov", "orange"]
    amount_fcfa: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    phone_number: str = Field(min_length=8, max_length=30)

class MobileMoneyInitiateResponse(BaseModel):
    reference: str
    provider: str
    amount_fcfa: Decimal
    status: str

class MobileMoneyWebhookRequest(BaseModel):
    reference: str
    status: Literal["success", "failed"]
    metadata: dict = Field(default_factory=dict)
