"""Add settling to the change log: who settled a held change, when, and whether it
applied or was refused. An undo is its own change that names the one it reverses.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tracker_changes",
        sa.Column(
            "settled_by_person_id",
            sa.String(),
            sa.ForeignKey("persons.id"),
            nullable=True,
        ),
    )
    op.add_column(
        "tracker_changes", sa.Column("settled_at", sa.String(), nullable=True)
    )
    op.add_column(
        "tracker_changes", sa.Column("settled_outcome", sa.String(), nullable=True)
    )
    op.create_check_constraint(
        "ck_tracker_changes_settled",
        "tracker_changes",
        "(state = 'settled') = (settled_outcome IS NOT NULL) "
        "AND (settled_outcome IS NULL OR settled_outcome IN ('applied', 'refused'))",
    )


def downgrade() -> None:
    op.drop_constraint("ck_tracker_changes_settled", "tracker_changes")
    op.drop_column("tracker_changes", "settled_outcome")
    op.drop_column("tracker_changes", "settled_at")
    op.drop_column("tracker_changes", "settled_by_person_id")
