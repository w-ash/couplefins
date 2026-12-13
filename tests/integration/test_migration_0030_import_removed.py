"""0030 revokes every live importer token, drops the import's keys, and downgrades to
an empty keys table."""

from uuid import uuid4

from sqlalchemy import create_engine, inspect, text

from alembic import command
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import alembic_config

_TOKEN = (
    "INSERT INTO service_tokens (id, name, role, token_hash, last_four, created_at, "
    "expires_at, revoked_at) VALUES (:id, :name, :role, :hash, 'abcd', "
    "'2026-12-01T00:00:00+00:00', '2027-12-01T00:00:00+00:00', :revoked)"
)
_REVOKED = "2026-12-05T00:00:00+00:00"


def test_live_importer_tokens_are_revoked_and_the_keys_table_dropped() -> None:
    sync_url = get_settings().database.sync_url
    config = alembic_config(sync_url)
    command.downgrade(config, "0029")
    engine = create_engine(sync_url)
    tokens = {
        "importer": ("importer", None),
        "importer-old": ("importer", _REVOKED),
        "sync": ("sync", None),
    }
    try:
        with engine.begin() as conn:
            for name, (role, revoked) in tokens.items():
                conn.execute(
                    text(_TOKEN),
                    {"id": str(uuid4()), "name": name, "role": role,
                     "hash": uuid4().hex * 2, "revoked": revoked},
                )  # fmt: skip
        command.upgrade(config, "head")
        with engine.connect() as conn:
            revoked_at = dict(
                conn.execute(text("SELECT name, revoked_at FROM service_tokens")).all()
            )
            assert not inspect(conn).has_table("tracker_import_keys")
        assert revoked_at["importer"] is not None
        assert revoked_at["importer-old"] == _REVOKED
        assert revoked_at["sync"] is None
        command.downgrade(config, "0029")
        with engine.connect() as conn:
            assert inspect(conn).has_table("tracker_import_keys")
            keys = conn.execute(text("SELECT count(*) FROM tracker_import_keys"))
            assert keys.scalar() == 0
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE service_tokens CASCADE"))
        engine.dispose()
