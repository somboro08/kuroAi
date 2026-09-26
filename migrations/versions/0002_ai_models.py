"""Create the AI model catalog."""
from collections.abc import Sequence
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "0002_ai_models"
down_revision: Union[str, None] = "0001_auth_organizations_api_keys"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        "ai_models",
        sa.Column("slug", sa.String(length=100), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("context_window", sa.Integer(), nullable=False),
        sa.Column("input_price", sa.Numeric(12, 6), nullable=False),
        sa.Column("output_price", sa.Numeric(12, 6), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.PrimaryKeyConstraint("slug"),
    )
    op.create_index("ix_ai_models_provider", "ai_models", ["provider"], unique=False)
    op.create_index("ix_ai_models_active", "ai_models", ["active"], unique=False)
    op.bulk_insert(
        sa.table(
            "ai_models",
            sa.column("slug", sa.String),
            sa.column("display_name", sa.String),
            sa.column("provider", sa.String),
            sa.column("context_window", sa.Integer),
            sa.column("input_price", sa.Numeric),
            sa.column("output_price", sa.Numeric),
            sa.column("active", sa.Boolean),
        ),
        [
            {"slug": "gpt-5", "display_name": "GPT-5", "provider": "openai", "context_window": 128000, "input_price": 0, "output_price": 0, "active": True},
            {"slug": "claude-sonnet-4", "display_name": "Claude Sonnet 4", "provider": "anthropic", "context_window": 200000, "input_price": 0, "output_price": 0, "active": True},
            {"slug": "gemini-2.5-flash", "display_name": "Gemini 2.5 Flash", "provider": "gemini", "context_window": 1000000, "input_price": 0, "output_price": 0, "active": True},
        ],
    )

def downgrade() -> None:
    op.drop_index("ix_ai_models_active", table_name="ai_models")
    op.drop_index("ix_ai_models_provider", table_name="ai_models")
    op.drop_table("ai_models")
