"""Add budgeted agent tasks and detailed usage attribution."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0008_agent_tasks"
down_revision: Union[str, None] = "0007_model_capabilities"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_tasks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("label", sa.String(length=150), nullable=False),
        sa.Column("max_budget_fcfa", sa.Numeric(18, 6), nullable=False),
        sa.Column("spent_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("reserved_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("max_iterations", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("iteration_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_tasks_project_id", "agent_tasks", ["project_id"])
    op.create_index("ix_agent_tasks_created_by", "agent_tasks", ["created_by"])
    op.create_index("ix_agent_tasks_status", "agent_tasks", ["status"])

    op.add_column("usage_logs", sa.Column("agent_task_id", sa.Uuid(), nullable=True))
    op.add_column("usage_logs", sa.Column("tool_calls_count", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("usage_logs", sa.Column("cache_hit", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index("ix_usage_logs_agent_task_id", "usage_logs", ["agent_task_id"])
    op.create_foreign_key(
        "fk_usage_logs_agent_task_id_agent_tasks",
        "usage_logs",
        "agent_tasks",
        ["agent_task_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    op.drop_constraint("fk_usage_logs_agent_task_id_agent_tasks", "usage_logs", type_="foreignkey")
    op.drop_index("ix_usage_logs_agent_task_id", table_name="usage_logs")
    op.drop_column("usage_logs", "cache_hit")
    op.drop_column("usage_logs", "tool_calls_count")
    op.drop_column("usage_logs", "agent_task_id")
    op.drop_index("ix_agent_tasks_status", table_name="agent_tasks")
    op.drop_index("ix_agent_tasks_created_by", table_name="agent_tasks")
    op.drop_index("ix_agent_tasks_project_id", table_name="agent_tasks")
    op.drop_table("agent_tasks")
