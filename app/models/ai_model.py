from decimal import Decimal
from sqlalchemy import Boolean, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column
from app.models.base import Base

class AIModel(Base):
    __tablename__ = "ai_models"
    slug: Mapped[str] = mapped_column(String(100), primary_key=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    provider: Mapped[str] = mapped_column(String(50), index=True, nullable=False)
    context_window: Mapped[int] = mapped_column(nullable=False)
    input_price: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    output_price: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    supports_chat: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_streaming: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_vision: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_tools: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    supports_embeddings: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
