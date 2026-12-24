"""Add client-reported agent tool costs."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0010_agent_tool_runs"
down_revision: Union[str, None] = "0009_chat_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_tasks",
        sa.Column("tool_cost_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"),
    )
    op.create_table(
        "agent_tool_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("tool_name", sa.String(length=100), nullable=False),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("reported_cost_fcfa", sa.Numeric(18, 6), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["task_id"], ["agent_tasks.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_tool_runs_task_id", "agent_tool_runs", ["task_id"])
    op.create_index("ix_agent_tool_runs_tool_name", "agent_tool_runs", ["tool_name"])


def downgrade() -> None:
    op.drop_index("ix_agent_tool_runs_tool_name", table_name="agent_tool_runs")
    op.drop_index("ix_agent_tool_runs_task_id", table_name="agent_tool_runs")
    op.drop_table("agent_tool_runs")
    op.drop_column("agent_tasks", "tool_cost_fcfa")
