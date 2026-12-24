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
