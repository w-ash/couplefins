"""Add work_captures and notice_events: what a person sends back from their daily
notice. A capture waits until filed as an item or dismissed with a reason; nothing is
deleted. Each tick, untick, or capture is kept by its event id, so a retried send lands
once and gets the same reply.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "work_captures",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column(
            "person_id", sa.String(), sa.ForeignKey("persons.id"), nullable=False
        ),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column("captured_at", sa.String(), nullable=False),
        sa.Column("event_id", sa.String(), nullable=True, unique=True),
        sa.Column(
            "filed_item_id", sa.String(), sa.ForeignKey("work_items.id"), nullable=True
        ),
        sa.Column("dismissed_reason", sa.String(), nullable=True),
        sa.CheckConstraint("btrim(text) <> ''", name="ck_work_captures_text"),
        sa.CheckConstraint(
            "filed_item_id IS NULL OR dismissed_reason IS NULL",
            name="ck_work_captures_outcome",
        ),
        sa.CheckConstraint(
            "dismissed_reason IS NULL OR btrim(dismissed_reason) <> ''",
            name="ck_work_captures_reason",
        ),
    )
    op.create_table(
        "notice_events",
        sa.Column("event_id", sa.String(), primary_key=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column(
            "person_id", sa.String(), sa.ForeignKey("persons.id"), nullable=False
        ),
        sa.Column("ref", sa.String(), nullable=True),
        sa.Column("received_at", sa.String(), nullable=False),
        sa.Column("reply", sa.String(), nullable=False),
        sa.CheckConstraint(
            "kind IN ('done', 'undone', 'capture')", name="ck_notice_events_kind"
        ),
    )


def downgrade() -> None:
    op.drop_table("notice_events")
    op.drop_table("work_captures")
