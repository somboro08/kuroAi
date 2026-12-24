"""Add explicit, nullable capability metadata to AI models."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0007_model_capabilities"
down_revision: Union[str, None] = "0006_wallet_precision"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    for name in (
        "supports_chat",
        "supports_streaming",
        "supports_vision",
        "supports_tools",
        "supports_embeddings",
    ):
        op.add_column("ai_models", sa.Column(name, sa.Boolean(), nullable=True))

    # Backfill only capabilities that the current adapters make clear.
    op.execute("UPDATE ai_models SET supports_vision = FALSE, supports_embeddings = FALSE")
    op.execute(
        "UPDATE ai_models SET supports_chat = TRUE, supports_streaming = TRUE "
        "WHERE slug NOT LIKE 'text-embedding-%'"
    )
    op.execute(
        "UPDATE ai_models SET supports_chat = FALSE, supports_streaming = FALSE "
        "WHERE slug LIKE 'text-embedding-%'"
    )
    op.execute(
        "UPDATE ai_models SET supports_embeddings = TRUE "
        "WHERE provider = 'openai' AND slug LIKE 'text-embedding-%'"
    )


def downgrade() -> None:
    for name in (
        "supports_embeddings",
        "supports_tools",
        "supports_vision",
        "supports_streaming",
        "supports_chat",
    ):
        op.drop_column("ai_models", name)
