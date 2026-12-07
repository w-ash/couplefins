"""Add apple_sub to persons.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-07
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "persons", sa.Column("apple_sub", sa.String, nullable=True, unique=True)
    )


def downgrade() -> None:
    op.drop_column("persons", "apple_sub")
