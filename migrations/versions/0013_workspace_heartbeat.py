"""Add last activity timestamps for renewable workspace idle leases."""
from collections.abc import Sequence
from typing import Union

from alembic import op
import sqlalchemy as sa

revision: str = "0013_workspace_heartbeat"
down_revision: Union[str, None] = "0012_agent_workspaces"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "agent_workspaces",
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_workspaces_last_activity_at", "agent_workspaces", ["last_activity_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_workspaces_last_activity_at", table_name="agent_workspaces")
    op.drop_column("agent_workspaces", "last_activity_at")
