"""Index the change log for the lean Home read.

``ix_changes_newest`` holds each applied change by field, record, and newest first, so
the newest applied change per record and field reads from the index alone.
``ix_changes_at`` serves the changes since a time, in log order.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0033"
down_revision: str | None = "0032"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_changes_newest",
        "changes",
        ["field", "record_id", sa.text("at DESC"), sa.text("seq DESC")],
        postgresql_where=sa.text("state = 'applied'"),
    )
    op.create_index("ix_changes_at", "changes", ["at", "seq"])


def downgrade() -> None:
    op.drop_index("ix_changes_at", table_name="changes")
    op.drop_index("ix_changes_newest", table_name="changes")
