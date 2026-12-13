"""Add phases, and withdraw every held change.

``work_phases`` holds the phases in order (``position``), each with an optional start
and end date (an end on or after the start). On ``work_items``: ``phase_id`` and
``priority`` (must, should, could, wont) on projects only, and ``position`` on items
under another only (named CHECKs). No row is added, and every existing item has none of
the three.

Agent changes now apply at once, so nothing is held: each change still held moves to
``withdrawn``, kept in the log and not applied (its value may be stale), and a change
can no longer be ``held``. A downgrade holds them again.

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-12
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECKS = (
    ("ck_work_items_priority", "priority IS NULL OR priority IN "
     "('must', 'should', 'could', 'wont')"),
    ("ck_work_items_phase_kind", "type = 'project' OR (phase_id IS NULL AND "
     "priority IS NULL)"),
    ("ck_work_items_position_kind", "parent_id IS NOT NULL OR position IS NULL"),
    ("ck_work_items_position", "position IS NULL OR position >= 0"),
)  # fmt: skip


_STATE = "ck_tracker_changes_state"


def upgrade() -> None:
    op.drop_constraint(_STATE, "tracker_changes", type_="check")
    op.execute("UPDATE tracker_changes SET state = 'withdrawn' WHERE state = 'held'")
    op.create_check_constraint(
        _STATE,
        "tracker_changes",
        "state IN ('applied', 'settled', 'undone', 'withdrawn')",
    )
    op.create_table(
        "work_phases",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("starts_on", sa.String(), nullable=True),
        sa.Column("ends_on", sa.String(), nullable=True),
        sa.CheckConstraint("btrim(name) <> ''", name="ck_work_phases_name"),
        sa.CheckConstraint("position >= 0", name="ck_work_phases_position"),
        sa.CheckConstraint(
            "starts_on IS NULL OR ends_on IS NULL OR ends_on >= starts_on",
            name="ck_work_phases_span",
        ),
    )
    op.add_column(
        "work_items",
        sa.Column(
            "phase_id",
            sa.String(),
            sa.ForeignKey("work_phases.id", name="fk_work_items_phase_id"),
            nullable=True,
        ),
    )
    op.add_column("work_items", sa.Column("priority", sa.String(), nullable=True))
    op.add_column("work_items", sa.Column("position", sa.Integer(), nullable=True))
    for name, rule in _CHECKS:
        op.create_check_constraint(name, "work_items", rule)


def downgrade() -> None:
    op.drop_constraint(_STATE, "tracker_changes", type_="check")
    op.execute("UPDATE tracker_changes SET state = 'held' WHERE state = 'withdrawn'")
    op.create_check_constraint(
        _STATE, "tracker_changes", "state IN ('applied', 'held', 'settled', 'undone')"
    )
    for name, _ in reversed(_CHECKS):
        op.drop_constraint(name, "work_items", type_="check")
    op.drop_column("work_items", "position")
    op.drop_column("work_items", "priority")
    op.drop_column("work_items", "phase_id")
    op.drop_table("work_phases")
