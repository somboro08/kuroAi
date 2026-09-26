"""Create wallets, wallet transactions and FCFA pricing rules."""
from collections.abc import Sequence
from typing import Union
from uuid import uuid4
from alembic import op
import sqlalchemy as sa

revision: str = "0004_wallet_billing"
down_revision: Union[str, None] = "0003_usage_logs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table("wallets", sa.Column("id", sa.Uuid(), nullable=False), sa.Column("organization_id", sa.Uuid(), nullable=False), sa.Column("balance_fcfa", sa.Numeric(18, 2), nullable=False), sa.Column("currency", sa.String(10), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False), sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="CASCADE"), sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("organization_id", name="uq_wallets_organization_id"))
    op.create_index("ix_wallets_organization_id", "wallets", ["organization_id"], unique=False)
    op.create_table("transactions", sa.Column("id", sa.Uuid(), nullable=False), sa.Column("wallet_id", sa.Uuid(), nullable=False), sa.Column("type", sa.String(20), nullable=False), sa.Column("provider", sa.String(20), nullable=False), sa.Column("amount_fcfa", sa.Numeric(18, 2), nullable=False), sa.Column("reference", sa.String(150), nullable=False), sa.Column("status", sa.String(20), nullable=False), sa.Column("metadata", sa.JSON(), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False), sa.ForeignKeyConstraint(["wallet_id"], ["wallets.id"], ondelete="CASCADE"), sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("reference", name="uq_transactions_reference"))
    op.create_index("ix_transactions_wallet_id", "transactions", ["wallet_id"], unique=False)
    op.create_index("ix_transactions_status", "transactions", ["status"], unique=False)
    op.create_table("pricing_rules", sa.Column("id", sa.Uuid(), nullable=False), sa.Column("model_slug", sa.String(100), nullable=False), sa.Column("provider", sa.String(50), nullable=False), sa.Column("input_fcfa_per_million", sa.Numeric(18, 6), nullable=False), sa.Column("output_fcfa_per_million", sa.Numeric(18, 6), nullable=False), sa.Column("active", sa.Boolean(), nullable=False), sa.PrimaryKeyConstraint("id"), sa.UniqueConstraint("model_slug", "provider", name="uq_pricing_rules_model_provider"))
    op.create_index("ix_pricing_rules_model_slug", "pricing_rules", ["model_slug"], unique=False)
    op.create_index("ix_pricing_rules_provider", "pricing_rules", ["provider"], unique=False)
    op.create_index("ix_pricing_rules_active", "pricing_rules", ["active"], unique=False)
    connection = op.get_bind()
    organizations = connection.execute(sa.text("SELECT id FROM organizations")).fetchall()
    if organizations:
        connection.execute(sa.text("INSERT INTO wallets (id, organization_id, balance_fcfa, currency) VALUES (:id, :organization_id, 0, 'FCFA')"), [{"id": str(uuid4()), "organization_id": str(row[0])} for row in organizations])
    pricing = [
        {"id": str(uuid4()), "model_slug": "gpt-5", "provider": "openai", "input_fcfa_per_million": 0, "output_fcfa_per_million": 0, "active": True},
        {"id": str(uuid4()), "model_slug": "claude-sonnet-4", "provider": "anthropic", "input_fcfa_per_million": 0, "output_fcfa_per_million": 0, "active": True},
        {"id": str(uuid4()), "model_slug": "gemini-2.5-flash", "provider": "gemini", "input_fcfa_per_million": 0, "output_fcfa_per_million": 0, "active": True},
    ]
    connection.execute(sa.text("INSERT INTO pricing_rules (id, model_slug, provider, input_fcfa_per_million, output_fcfa_per_million, active) VALUES (:id, :model_slug, :provider, :input_fcfa_per_million, :output_fcfa_per_million, :active)"), pricing)

def downgrade() -> None:
    op.drop_index("ix_pricing_rules_active", table_name="pricing_rules")
    op.drop_index("ix_pricing_rules_provider", table_name="pricing_rules")
    op.drop_index("ix_pricing_rules_model_slug", table_name="pricing_rules")
    op.drop_table("pricing_rules")
    op.drop_index("ix_transactions_status", table_name="transactions")
    op.drop_index("ix_transactions_wallet_id", table_name="transactions")
    op.drop_table("transactions")
    op.drop_index("ix_wallets_organization_id", table_name="wallets")
    op.drop_table("wallets")
