"""0031 drops the priority list tables and their changes, keeps every other change,
and downgrades to the empty tables."""

from uuid import uuid4

from sqlalchemy import create_engine, inspect, text

from alembic import command
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import alembic_config

_TABLES = {"priority_lists", "priority_list_steps", "priority_list_step_items"}

_ROWS = (
    "SELECT (SELECT count(*) FROM priority_lists) "
    "+ (SELECT count(*) FROM priority_list_steps) "
    "+ (SELECT count(*) FROM priority_list_step_items)"
)

_CHANGE = (
    "INSERT INTO tracker_changes (id, at, actor_kind, channel, record_table, "
    "record_id, field, why, state) VALUES (:id, '2026-12-12T00:00:00+00:00', "
    "'person', 'web', :table, :record, 'step 1', 'Wrote a new list', 'applied')"
)


def test_priority_lists_go_with_their_changes_and_come_back_empty() -> None:
    sync_url = get_settings().database.sync_url
    config = alembic_config(sync_url)
    command.downgrade(config, "0030")
    engine = create_engine(sync_url)
    listed, kept = str(uuid4()), str(uuid4())
    try:
        with engine.begin() as conn:
            for change_id, table in ((listed, "priority_lists"), (kept, "work_items")):
                conn.execute(
                    text(_CHANGE),
                    {"id": change_id, "table": table, "record": str(uuid4())},
                )
        command.upgrade(config, "head")
        with engine.connect() as conn:
            left = conn.execute(text("SELECT id FROM tracker_changes")).scalars().all()
            assert left == [kept]
            assert _TABLES.isdisjoint(inspect(conn).get_table_names())
        command.downgrade(config, "0030")
        with engine.connect() as conn:
            assert set(inspect(conn).get_table_names()) >= _TABLES
            assert conn.execute(text(_ROWS)).scalar() == 0
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE tracker_changes CASCADE"))
        engine.dispose()
