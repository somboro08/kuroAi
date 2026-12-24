from decimal import Decimal
from pydantic import BaseModel, ConfigDict


class AIModelResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    slug: str
    display_name: str
    provider: str
    context_window: int
    input_price: Decimal
    output_price: Decimal
    active: bool


class ModelListItem(BaseModel):
    id: str
    object: str = "model"
    created: int = 0
    owned_by: str
    display_name: str
    context_window: int
    input_price: Decimal
    output_price: Decimal
    pricing_configured: bool


class ModelListResponse(BaseModel):
    object: str = "list"
    data: list[ModelListItem]
