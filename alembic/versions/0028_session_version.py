"""Add persons.session_version: the number a session token must carry.

Raising it ends every session the person has. Existing tokens carry no number,
which counts as 0, so the upgrade ends no session.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "persons",
        sa.Column("session_version", sa.Integer, nullable=False, server_default="0"),
    )


def downgrade() -> None:
    op.drop_column("persons", "session_version")
