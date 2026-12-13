"""Remove the one-time import: revoke every live importer token and drop its keys.

The import ran once, for the cutover, and is gone, with the ``importer`` role. A token
of the role is revoked (kept, as 0025 kept the roles it retired) and holds no scope
since the role is gone. ``tracker_import_keys`` held only the keys the import matched
records by. A downgrade brings back the empty table; the tokens stay revoked.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE service_tokens SET revoked_at = to_char("
        "now() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"+00:00\"') "
        "WHERE revoked_at IS NULL AND role = 'importer'"
    )
    op.drop_table("tracker_import_keys")


def downgrade() -> None:
    op.create_table(
        "tracker_import_keys",
        sa.Column("kind", sa.String(), primary_key=True),
        sa.Column("key", sa.String(), primary_key=True),
        sa.Column("record_id", sa.String(), nullable=False),
        sa.Column("imported_at", sa.String(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('items', 'links', 'parties', 'places', 'changes')",
            name="ck_tracker_import_keys_kind",
        ),
    )
