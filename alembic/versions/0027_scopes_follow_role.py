"""Drop service_tokens.scopes: a token's scopes follow its role.

The app derives a token's scopes from its role on every request, so a change to a
role's scope set reaches every live token at once, with no rotation.

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_service_tokens_scopes"
# The role scope sets as of this revision, to fill the column again on a downgrade.
_SCOPES = {
    "sync": "tracker:read tracker:export notices:read notices:reply finance:read "
    "snapshots:write",
    "agent-read": "tracker:read",
    "agent-write": "tracker:read tracker:write",
    "importer": "import:write tracker:read tracker:export",
}


def upgrade() -> None:
    op.drop_constraint(_CHECK, "service_tokens", type_="check")
    op.drop_column("service_tokens", "scopes")


def downgrade() -> None:
    op.add_column("service_tokens", sa.Column("scopes", sa.String(), nullable=True))
    fill = sa.text("UPDATE service_tokens SET scopes = :scopes WHERE role = :role")
    for role, scopes in _SCOPES.items():
        op.execute(fill.bindparams(scopes=scopes, role=role))
    op.execute("UPDATE service_tokens SET scopes = 'retired' WHERE scopes IS NULL")
    op.alter_column("service_tokens", "scopes", nullable=False)
    op.create_check_constraint(_CHECK, "service_tokens", "scopes <> ''")
