"""Add atomic wallet fund reservations."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0011_wallet_reservations"
down_revision: Union[str, None] = "0010_agent_tool_runs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("wallets", sa.Column("reserved_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"))
    op.create_table(
        "wallet_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("wallet_id", sa.Uuid(), nullable=False),
        sa.Column("reference", sa.String(length=150), nullable=False),
        sa.Column("amount_fcfa", sa.Numeric(18, 6), nullable=False),
        sa.Column("settled_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("metadata", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference", name="uq_wallet_reservations_reference"),
    )
    op.create_index("ix_wallet_reservations_wallet_id", "wallet_reservations", ["wallet_id"])
    op.create_index("ix_wallet_reservations_status", "wallet_reservations", ["status"])
    op.create_index("ix_wallet_reservations_expires_at", "wallet_reservations", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_wallet_reservations_expires_at", table_name="wallet_reservations")
    op.drop_index("ix_wallet_reservations_status", table_name="wallet_reservations")
    op.drop_index("ix_wallet_reservations_wallet_id", table_name="wallet_reservations")
    op.drop_table("wallet_reservations")
    op.drop_column("wallets", "reserved_fcfa")
