"""0032 renames the home tables, their constraints and sequences, and the record kinds,
and downgrades to the old names and kinds."""

from uuid import uuid4

from sqlalchemy import create_engine, inspect, text

from alembic import command
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import alembic_config

_TABLES = {
    "work_items": "items",
    "work_item_dates": "item_dates",
    "work_item_former_ids": "item_former_ids",
    "work_links": "item_blockers",
    "work_item_places": "item_places",
    "work_phases": "phases",
    "work_captures": "captures",
    "tracker_changes": "changes",
}
_KINDS = {
    "work_items": "item",
    "work_links": "blocker",
    "work_item_dates": "item_date",
    "work_item_places": "item_place",
    "work_phases": "phase",
    "work_captures": "capture",
    "parties": "party",
    "places": "place",
}
_CHANGE = (
    "INSERT INTO tracker_changes (id, at, actor_kind, channel, record_table, "
    "record_id, field, why, state) VALUES (:id, '2026-12-18T00:00:00+00:00', "
    "'person', 'web', :kind, :record, 'title', 'Renamed', 'applied')"
)
# Every name in the schema that still says work or tracker.
_OLD_NAMES = (
    "SELECT conname FROM pg_constraint WHERE connamespace = 'public'::regnamespace "
    "AND conname ~ '(work|tracker)' UNION ALL SELECT relname FROM pg_class "
    "WHERE relnamespace = 'public'::regnamespace AND relname ~ '(work|tracker)'"
)


def test_the_home_names_come_in_and_go_back() -> None:
    sync_url = get_settings().database.sync_url
    config = alembic_config(sync_url)
    command.downgrade(config, "0031")
    engine = create_engine(sync_url)
    ids = {kind: str(uuid4()) for kind in _KINDS}
    try:
        with engine.begin() as conn:
            for kind, change_id in ids.items():
                conn.execute(
                    text(_CHANGE),
                    {"id": change_id, "kind": kind, "record": str(uuid4())},
                )
        command.upgrade(config, "head")
        with engine.connect() as conn:
            assert set(inspect(conn).get_table_names()) >= set(_TABLES.values())
            assert conn.execute(text(_OLD_NAMES)).scalars().all() == []
            kinds = dict(
                conn.execute(text("SELECT id, record_kind FROM changes")).all()
            )
            assert kinds == {ids[old]: new for old, new in _KINDS.items()}
            # The ref and seq defaults follow their renamed sequences.
            ref = conn.execute(
                text(
                    "INSERT INTO items (id, type, title, status, created_at) "
                    "VALUES (:id, 'project', 'Shed', 'proposed', '2026-12-18') "
                    "RETURNING ref"
                ),
                {"id": str(uuid4())},
            ).scalar()
            seq = conn.execute(
                text(
                    "INSERT INTO changes (id, at, actor_kind, channel, record_kind, "
                    "record_id, field, why, state) VALUES (:id, '2026-12-18', "
                    "'person', 'web', 'item', :record, 'title', 'Renamed', "
                    "'applied') RETURNING seq"
                ),
                {"id": str(uuid4()), "record": str(uuid4())},
            ).scalar()
            assert ref is not None
            assert seq is not None
            conn.rollback()
        command.downgrade(config, "0031")
        with engine.connect() as conn:
            assert set(inspect(conn).get_table_names()) >= set(_TABLES)
            back = dict(
                conn.execute(text("SELECT id, record_table FROM tracker_changes")).all()
            )
            assert back == {change_id: kind for kind, change_id in ids.items()}
            old_names = set(conn.execute(text(_OLD_NAMES)).scalars())
            assert {
                "work_items_pkey",
                "ck_work_items_owner_kind",
                "uq_work_links_active",
                "work_item_ref_seq",
                "tracker_changes_seq_seq",
            } <= old_names
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE changes CASCADE"))
        engine.dispose()
