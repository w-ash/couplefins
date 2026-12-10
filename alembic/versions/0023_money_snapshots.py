"""Add area_snapshots and cost_line_snapshots: the outside plan model's dated figures.

Written only through the snapshot push. One push is one as_of for both tables; every
push is kept, so trends read each date's newest push. A cost line names exactly one
area (rule 4). Money is a decimal string, as elsewhere. No data step.

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _money(name: str) -> sa.Column[str]:
    return sa.Column(name, sa.String(), nullable=True)


def upgrade() -> None:
    op.create_table(
        "area_snapshots",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("push_id", sa.String(), nullable=False),
        sa.Column("as_of", sa.String(), nullable=False),
        sa.Column("received_at", sa.String(), nullable=False),
        sa.Column("area_key", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        _money("budget"),
        _money("committed"),
        _money("forecast"),
        _money("spent"),
        sa.CheckConstraint("btrim(area_key) <> ''", name="ck_area_snapshots_key"),
    )
    op.create_index(
        "ix_area_snapshots_as_of", "area_snapshots", ["as_of", "received_at"]
    )
    op.create_table(
        "cost_line_snapshots",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("push_id", sa.String(), nullable=False),
        sa.Column("as_of", sa.String(), nullable=False),
        sa.Column("received_at", sa.String(), nullable=False),
        sa.Column("line_key", sa.String(), nullable=False),
        sa.Column("area_key", sa.String(), nullable=False),
        sa.Column("item_ref", sa.String(), nullable=True),
        sa.Column("label", sa.String(), nullable=False),
        _money("low"),
        _money("high"),
        sa.Column("basis", sa.String(), nullable=True),
        _money("committed"),
        _money("paid"),
        _money("forecast"),
        sa.Column("payee", sa.String(), nullable=True),
        sa.CheckConstraint("btrim(area_key) <> ''", name="ck_cost_line_snapshots_area"),
    )
    op.create_index("ix_cost_line_snapshots_push", "cost_line_snapshots", ["push_id"])


def downgrade() -> None:
    op.drop_table("cost_line_snapshots")
    op.drop_table("area_snapshots")
