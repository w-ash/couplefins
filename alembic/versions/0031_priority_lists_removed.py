"""Remove priority lists: drop their three tables and their changes.

Phase, priority, and position order the projects; a written list is gone. The change
log rows whose ``record_table`` is ``priority_lists`` go with the tables, since no record
is left for them to describe. A downgrade brings back the three tables as 0021 made them,
empty; the deleted changes are not restored.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-18
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for table in ("priority_list_step_items", "priority_list_steps", "priority_lists"):
        op.drop_table(table)
    op.execute("DELETE FROM tracker_changes WHERE record_table = 'priority_lists'")


def downgrade() -> None:
    op.create_table(
        "priority_lists",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "writer_person_id",
            sa.String(),
            sa.ForeignKey("persons.id"),
            nullable=False,
        ),
        sa.Column("written_at", sa.String(), nullable=False),
    )
    op.create_table(
        "priority_list_steps",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "list_id", sa.String(), sa.ForeignKey("priority_lists.id"), nullable=False
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.UniqueConstraint(
            "list_id", "position", name="uq_priority_list_steps_position"
        ),
        sa.CheckConstraint("btrim(text) <> ''", name="ck_priority_list_steps_text"),
    )
    op.create_table(
        "priority_list_step_items",
        sa.Column(
            "step_id",
            sa.String(),
            sa.ForeignKey("priority_list_steps.id"),
            primary_key=True,
        ),
        sa.Column(
            "item_id", sa.String(), sa.ForeignKey("work_items.id"), primary_key=True
        ),
    )
