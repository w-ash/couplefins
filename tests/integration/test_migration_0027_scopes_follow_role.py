"""A token stored with a stale scope list holds its role's scopes after the upgrade."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import create_engine, text

from alembic import command
from src.config.settings import get_settings
from src.domain.service_tokens import ROLES, compose, token_hash
from src.infrastructure.persistence.database.db_connection import (
    alembic_config,
    run_migrations,
)
from tests.integration.api._tokens import Bearer
from tests.integration.conftest import app_client

SECRET = compose("S" * 32)


async def test_a_sync_token_with_old_scopes_reads_the_ledger_after_the_upgrade() -> (
    None
):
    sync_url = get_settings().database.sync_url
    command.downgrade(alembic_config(sync_url), "0026")
    engine = create_engine(sync_url)
    now = datetime.now(UTC)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO service_tokens (id, name, role, scopes, token_hash, "
                    "last_four, note, created_at, expires_at) VALUES (:id, 'sync', "
                    "'sync', 'tracker:read notices:read notices:reply', :hash, :four, "
                    "'', :created, :expires)"
                ),
                {
                    "id": str(uuid4()),
                    "hash": token_hash(SECRET),
                    "four": SECRET[-4:],
                    "created": now.isoformat(),
                    "expires": (now + timedelta(days=30)).isoformat(),
                },
            )
        run_migrations(sync_url)
        async with app_client() as client:
            sync = Bearer(SECRET)
            assert (
                await client.get("/api/ext/v1/money/meta", auth=sync)
            ).status_code == 200
            me = (await client.get("/api/ext/v1/token", auth=sync)).json()
            assert tuple(me["scopes"]) == ROLES["sync"].scopes
    finally:
        with engine.begin() as conn:
            conn.execute(text("DELETE FROM service_tokens"))
        engine.dispose()
        run_migrations(sync_url)
