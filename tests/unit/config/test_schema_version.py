"""The schema version the app expects is the Alembic head."""

from alembic.script import ScriptDirectory

from src.config.constants import AppConfig
from src.infrastructure.persistence.database.db_connection import alembic_config


def test_schema_version_is_the_alembic_head() -> None:
    script = ScriptDirectory.from_config(alembic_config("postgresql://unused"))
    assert script.get_heads() == [AppConfig.SCHEMA_VERSION]
