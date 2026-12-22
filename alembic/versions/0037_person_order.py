"""Add ``persons.created_order``, the order every read lists the household's people in.

Postgres numbers the rows already there in the order a scan reads them, which is the
order the pages show now, so no page swaps the two people.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-21
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "persons",
        sa.Column(
            "created_order",
            sa.BigInteger(),
            sa.Identity(always=False),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("persons", "created_order")
