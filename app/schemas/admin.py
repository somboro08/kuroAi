from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PricingRuleUpdate(BaseModel):
    input_fcfa_per_million: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    output_fcfa_per_million: Decimal = Field(ge=0, max_digits=18, decimal_places=6)
    active: bool = True


class AdminPricingItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    model_slug: str
    display_name: str
    provider: str
    model_active: bool
    billing_mode: Literal["chat", "embedding"] = "chat"
    input_fcfa_per_million: Decimal | None = None
    output_fcfa_per_million: Decimal | None = None
    rule_active: bool = False
    pricing_configured: bool = False


class AdminPricingList(BaseModel):
    items: list[AdminPricingItem]


class AdminAccessResponse(BaseModel):
    is_admin: bool


class AdminModelCreate(BaseModel):
    slug: str = Field(min_length=3, max_length=100, pattern=r"^[a-z0-9][a-z0-9._-]*$")
    display_name: str = Field(min_length=2, max_length=150)
    provider: Literal["openai", "anthropic", "gemini"]
    context_window: int = Field(gt=0, le=10_000_000)
    active: bool = False
    supports_chat: bool | None = None
    supports_streaming: bool | None = None
    supports_vision: bool | None = False
    supports_tools: bool | None = None
    supports_embeddings: bool | None = False


class AdminModelUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=150)
    context_window: int | None = Field(default=None, gt=0, le=10_000_000)
    active: bool | None = None
    supports_chat: bool | None = None
    supports_streaming: bool | None = None
    supports_vision: bool | None = None
    supports_tools: bool | None = None
    supports_embeddings: bool | None = None


class AdminModelItem(BaseModel):
    slug: str
    display_name: str
    provider: str
    context_window: int
    active: bool
    supports_chat: bool | None = None
    supports_streaming: bool | None = None
    supports_vision: bool | None = None
    supports_tools: bool | None = None
    supports_embeddings: bool | None = None


class AdminModelList(BaseModel):
    items: list[AdminModelItem]
