"""Add service_tokens: named, scoped, expiring bearer tokens for jobs and agents.

Only the secret's SHA-256 and its last four characters are stored. A name is unique
among tokens that are neither revoked nor rotated away (a partial index). Tokens are
never deleted. Dates are strings, as elsewhere. No data step: the table starts empty.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-10
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "service_tokens",
        sa.Column("id", sa.String(), primary_key=True),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("scopes", sa.String(), nullable=False),
        sa.Column(
            "for_person_id", sa.String(), sa.ForeignKey("persons.id"), nullable=True
        ),
        sa.Column("token_hash", sa.String(), nullable=False, unique=True),
        sa.Column("last_four", sa.String(), nullable=False),
        sa.Column("note", sa.String(), nullable=False, server_default=""),
        sa.Column("created_at", sa.String(), nullable=False),
        sa.Column(
            "created_by_person_id",
            sa.String(),
            sa.ForeignKey("persons.id"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.String(), nullable=False),
        sa.Column("last_used_at", sa.String(), nullable=True),
        sa.Column("last_used_route", sa.String(), nullable=True),
        sa.Column(
            "rotated_from_id",
            sa.String(),
            sa.ForeignKey("service_tokens.id"),
            nullable=True,
        ),
        sa.Column("overlap_ends_at", sa.String(), nullable=True),
        sa.Column("revoked_at", sa.String(), nullable=True),
        sa.Column(
            "revoked_by_person_id",
            sa.String(),
            sa.ForeignKey("persons.id"),
            nullable=True,
        ),
        sa.Column("failed_uses", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_failed_at", sa.String(), nullable=True),
        sa.Column("last_failed_reason", sa.String(), nullable=True),
        sa.CheckConstraint(
            "char_length(token_hash) = 64", name="ck_service_tokens_hash_length"
        ),
        sa.CheckConstraint(
            "char_length(last_four) = 4", name="ck_service_tokens_last_four"
        ),
        sa.CheckConstraint("scopes <> ''", name="ck_service_tokens_scopes"),
        sa.CheckConstraint(
            "role NOT LIKE 'agent:%' OR for_person_id IS NOT NULL",
            name="ck_service_tokens_agent_person",
        ),
    )
    op.create_index(
        "uq_service_tokens_current_name",
        "service_tokens",
        ["name"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND overlap_ends_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_index("uq_service_tokens_current_name", table_name="service_tokens")
    op.drop_table("service_tokens")
