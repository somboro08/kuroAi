"""Increase wallet precision for per-token FCFA billing."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_wallet_precision"
down_revision: Union[str, None] = "0005_sdk_embeddings"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.alter_column(
        "wallets",
        "balance_fcfa",
        existing_type=sa.Numeric(18, 2),
        type_=sa.Numeric(18, 6),
        existing_nullable=False,
    )
    op.alter_column(
        "transactions",
        "amount_fcfa",
        existing_type=sa.Numeric(18, 2),
        type_=sa.Numeric(18, 6),
        existing_nullable=False,
    )


def downgrade() -> None:
    op.alter_column(
        "transactions",
        "amount_fcfa",
        existing_type=sa.Numeric(18, 6),
        type_=sa.Numeric(18, 2),
        existing_nullable=False,
    )
    op.alter_column(
        "wallets",
        "balance_fcfa",
        existing_type=sa.Numeric(18, 6),
        type_=sa.Numeric(18, 2),
        existing_nullable=False,
    )
