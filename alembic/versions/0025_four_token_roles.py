"""Four token roles: sync, agent-read, agent-write, importer.

An agent token (``agent-read`` or ``agent-write``) acts for one person. Tokens of the
retired roles (``reader``, ``money-push``, ``agent:<name>``) are revoked: no role
accepts them, and they cannot be rotated.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-11
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_service_tokens_agent_person"


def upgrade() -> None:
    op.drop_constraint(_CHECK, "service_tokens", type_="check")
    op.create_check_constraint(
        _CHECK,
        "service_tokens",
        "role NOT IN ('agent-read', 'agent-write') OR for_person_id IS NOT NULL",
    )
    op.execute(
        "UPDATE service_tokens SET revoked_at = to_char("
        "now() AT TIME ZONE 'UTC', 'YYYY-MM-DD\"T\"HH24:MI:SS.US\"+00:00\"') "
        "WHERE revoked_at IS NULL "
        "AND role NOT IN ('sync', 'agent-read', 'agent-write', 'importer')"
    )


def downgrade() -> None:
    op.drop_constraint(_CHECK, "service_tokens", type_="check")
    op.create_check_constraint(
        _CHECK,
        "service_tokens",
        "role NOT LIKE 'agent:%' OR for_person_id IS NOT NULL",
    )
