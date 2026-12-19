"""Add ``parties.merged_into_id``, the party a duplicate was merged into.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-19
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "parties",
        sa.Column(
            "merged_into_id",
            sa.String(),
            sa.ForeignKey(
                "parties.id",
                name="fk_parties_merged_into_id",
                deferrable=True,
                initially="DEFERRED",
            ),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_parties_merged_into", "parties", "merged_into_id <> id"
    )


def downgrade() -> None:
    op.drop_column("parties", "merged_into_id")
