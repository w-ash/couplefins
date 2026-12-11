"""Add tracker_changes.agent_label: the label an agent sends with a write.

Agents that share one token tell their changes apart by it. It is self-declared, so it
is not proof of who wrote. Only an agent's change has one.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_tracker_changes_agent_label"


def upgrade() -> None:
    op.add_column(
        "tracker_changes", sa.Column("agent_label", sa.String(), nullable=True)
    )
    op.create_check_constraint(
        _CHECK,
        "tracker_changes",
        "agent_label IS NULL OR (actor_kind = 'agent' "
        "AND char_length(agent_label) BETWEEN 1 AND 40)",
    )


def downgrade() -> None:
    op.drop_constraint(_CHECK, "tracker_changes", type_="check")
    op.drop_column("tracker_changes", "agent_label")
