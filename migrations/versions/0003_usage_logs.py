"""Create usage and billing logs."""
from collections.abc import Sequence
from typing import Union
from alembic import op
import sqlalchemy as sa

revision: str = "0003_usage_logs"
down_revision: Union[str, None] = "0002_ai_models"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    op.create_table(
        "usage_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("api_key_id", sa.Uuid(), nullable=True),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("model", sa.String(length=100), nullable=False),
        sa.Column("provider", sa.String(length=50), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("provider_cost", sa.Numeric(14, 8), nullable=False),
        sa.Column("customer_price", sa.Numeric(14, 8), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["api_key_id"], ["api_keys.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    for name, column in (("api_key_id", "api_key_id"), ("project_id", "project_id"), ("model", "model"), ("provider", "provider"), ("status", "status"), ("created_at", "created_at")):
        op.create_index(f"ix_usage_logs_{name}", "usage_logs", [column], unique=False)

def downgrade() -> None:
    for name in ("created_at", "status", "provider", "model", "project_id", "api_key_id"):
        op.drop_index(f"ix_usage_logs_{name}", table_name="usage_logs")
    op.drop_table("usage_logs")
