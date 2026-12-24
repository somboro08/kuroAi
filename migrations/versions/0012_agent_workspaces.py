"""Add persistent agent workspace lifecycle records."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0012_agent_workspaces"
down_revision: Union[str, None] = "0011_wallet_reservations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "agent_workspaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("task_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("template", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="provisioning"),
        sa.Column("runtime_id", sa.String(length=128), nullable=True),
        sa.Column("idle_timeout_seconds", sa.Integer(), nullable=False, server_default="3600"),
        sa.Column("cpu_limit", sa.String(length=16), nullable=False, server_default="1"),
        sa.Column("memory_limit_mb", sa.Integer(), nullable=False, server_default="1024"),
        sa.Column("disk_limit_mb", sa.Integer(), nullable=False, server_default="2048"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("stopped_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["task_id"], ["agent_tasks.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("runtime_id", name="uq_agent_workspaces_runtime_id"),
    )
    op.create_index("ix_agent_workspaces_task_id", "agent_workspaces", ["task_id"])
    op.create_index("ix_agent_workspaces_project_id", "agent_workspaces", ["project_id"])
    op.create_index("ix_agent_workspaces_created_by", "agent_workspaces", ["created_by"])
    op.create_index("ix_agent_workspaces_status", "agent_workspaces", ["status"])


def downgrade() -> None:
    op.drop_index("ix_agent_workspaces_status", table_name="agent_workspaces")
    op.drop_index("ix_agent_workspaces_created_by", table_name="agent_workspaces")
    op.drop_index("ix_agent_workspaces_project_id", table_name="agent_workspaces")
    op.drop_index("ix_agent_workspaces_task_id", table_name="agent_workspaces")
    op.drop_table("agent_workspaces")
