"""0034 moves each item's ``miss_cost`` to the end of its notes, records each move as a
notes change by the system on channel ``migration``, so the home version moves but no
item's last change does, and drops the column. Its downgrade restores each value and
its notes from its own changes, leaves every row as the earlier release reads it, and
an upgrade after it moves each value once."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import alembic_config
from src.infrastructure.persistence.repositories.home_repository import (
    ChangeRepository,
)

_PARTY = "INSERT INTO parties (id, name, kind) VALUES (:id, 'Oak Fence Co', 'firm')"
_ITEM = (
    "INSERT INTO items (id, type, title, parent_id, status, created_at, notes, "
    "firm_due, firm_due_set_by_party_id, miss_cost) VALUES (:id, :type, 'Item', "
    ":parent, :status, '2026-12-12T00:00:00+00:00', :notes, :due, :party, :cost)"
)
_EARLIER_AT = datetime(2026, 12, 18, tzinfo=UTC)
_CHANGE = (
    "INSERT INTO changes (id, at, actor_kind, person_id, channel, record_kind, "
    "record_id, field, why, state) VALUES (:id, :at, 'person', NULL, 'web', 'item', "
    ":record, 'title', 'Renamed', 'applied')"
)
_ITEMS = "SELECT id, miss_cost, notes FROM items"
_LINE = "If the firm due is missed: "
_LOG = (
    "SELECT id, record_id, actor_kind, person_id, channel, record_kind, field, "
    "old_value, new_value, state FROM changes ORDER BY seq"
)


async def _version(session: AsyncSession) -> str | None:
    """The home version as the app reads it at boot, with no transaction left open."""
    found = await ChangeRepository(session).newest_id()
    await session.rollback()
    return found


async def _last_changes(session: AsyncSession) -> dict[UUID, datetime]:
    found = await ChangeRepository(session).last_change_times()
    await session.rollback()
    return found


def _rows(engine: Engine, sql: str) -> list[tuple[object, ...]]:
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(sql))]


# Each item's notes and value before 0034, by name; the project holds the tasks.
_ROWS = {
    "project": ("project", "", None),
    "empty": ("task", "", "a late fee"),
    "noted": ("task", "Call first", "The crew moves on"),
    "none": ("task", "Keep the gate shut", None),
}


def _seed(
    engine: Engine, rows: dict[str, tuple[str, str, str | None]] = _ROWS
) -> tuple[dict[str, str], str]:
    """The items of ``rows``, a party (``party``), and one earlier change: the ids by
    name, and the change's."""
    ids = {name: str(uuid4()) for name in (*rows, "party")}
    party, earlier = ids["party"], str(uuid4())
    with engine.begin() as conn:
        conn.execute(text(_PARTY), {"id": party})
        for name, (kind, notes, cost) in rows.items():
            conn.execute(
                text(_ITEM),
                {"id": ids[name], "type": kind,
                 "parent": None if kind == "project" else ids["project"],
                 "status": "proposed" if kind == "project" else "open",
                 "notes": notes, "cost": cost,
                 "due": "2027-02-01" if cost else None,
                 "party": party if cost else None},
            )  # fmt: skip
        conn.execute(
            text(_CHANGE),
            {"id": earlier, "at": _EARLIER_AT.isoformat(), "record": ids["noted"]},
        )
    return ids, earlier


async def test_each_value_moves_to_its_notes_and_back(
    db_session: AsyncSession,
) -> None:
    sync_url = get_settings().database.sync_url
    config = alembic_config(sync_url)
    command.downgrade(config, "0033")
    engine = create_engine(sync_url)
    try:
        ids, earlier = _seed(engine)
        seeded = set(_rows(engine, _ITEMS))
        assert await _version(db_session) == earlier

        command.upgrade(config, "head")
        notes = dict(_rows(engine, "SELECT id, notes FROM items"))
        log = _rows(engine, _LOG)
        with engine.connect() as conn:
            columns = {c["name"] for c in inspect(conn).get_columns("items")}
        assert notes == {
            ids["project"]: "",
            ids["empty"]: f"{_LINE}a late fee",
            ids["noted"]: f"Call first\n{_LINE}The crew moves on",
            ids["none"]: "Keep the gate shut",
        }
        assert log[0][0] == earlier
        assert {row[1:] for row in log[1:]} == {
            (ids[name], "system", None, "migration", "item", "notes", _ROWS[name][1],
             notes[ids[name]], "applied")
            for name in ("empty", "noted")
        }  # fmt: skip
        assert "miss_cost" not in columns
        # The version names the newest change: one the migration wrote, after `earlier`.
        assert await _version(db_session) == log[-1][0] != earlier
        # No item's last change is the migration's.
        assert await _last_changes(db_session) == {UUID(ids["noted"]): _EARLIER_AT}

        command.downgrade(config, "0033")
        assert set(_rows(engine, _ITEMS)) == seeded
        assert _rows(engine, "SELECT id FROM changes") == [(earlier,)]

        command.upgrade(config, "head")
        assert dict(_rows(engine, "SELECT id, notes FROM items")) == notes
        assert len(_rows(engine, _LOG)) == len(log)
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE items, parties, changes CASCADE"))
        engine.dispose()


# Rows the app could change after the upgrade, by name: (kind, notes, value).
_CHANGED_ROWS: dict[str, tuple[str, str, str | None]] = {
    "project": ("project", "", None),
    "cleared": ("task", "", "a late fee"),
    "later_due": ("task", "Ask twice", None),
    "blank": ("task", "", "  "),
    "noted": ("task", "Call first", "The crew moves on"),
}
_OTHER_MIGRATION = (
    "INSERT INTO changes (id, at, actor_kind, channel, record_kind, record_id, field, "
    "old_value, new_value, why, state) VALUES (:id, '2026-12-20T00:00:00+00:00', "
    "'system', 'migration', 'item', :record, 'notes', 'a', 'b', 'A later migration', "
    "'applied')"
)


def _check(engine: Engine, name: str) -> tuple[str, bool]:
    """A check's definition and whether it holds for every row."""
    with engine.connect() as conn:
        definition, valid = conn.execute(
            text(
                "SELECT pg_get_constraintdef(oid), convalidated FROM pg_constraint "
                "WHERE conname = :name"
            ),
            {"name": name},
        ).one()
    return str(definition), bool(valid)


def _upgrade_then_change(engine: Engine) -> dict[str, str]:
    """0034 over ``_CHANGED_ROWS``, then the changes a person could make after it."""
    ids, _ = _seed(engine, _CHANGED_ROWS)
    command.upgrade(alembic_config(get_settings().database.sync_url), "head")
    with engine.begin() as conn:
        for sql, name in (
            ("SET firm_due = NULL, firm_due_set_by_party_id = NULL", "cleared"),
            ("SET firm_due = '2027-03-01', firm_due_set_by_party_id = :party",
             "later_due"),
            ("SET notes = notes || E'\\nand more'", "noted"),
        ):  # fmt: skip
            conn.execute(
                text(f"UPDATE items {sql} WHERE id = :id"),
                {"id": ids[name], "party": ids["party"]},
            )
    return ids


async def test_rows_changed_after_the_upgrade_come_back_readable() -> None:
    """A firm due cleared since keeps the line in its notes and gets no value; a due
    with no value gets the empty one; an edited note loses exactly its line. The check
    holds for every row, and an upgrade after it leaves one line."""
    config = alembic_config(get_settings().database.sync_url)
    command.downgrade(config, "0033")
    engine = create_engine(get_settings().database.sync_url)
    try:
        ids = _upgrade_then_change(engine)
        command.downgrade(config, "0033")
        back = {i: (cost, notes) for i, cost, notes in _rows(engine, _ITEMS)}
        assert back == {
            ids["project"]: (None, ""),
            ids["cleared"]: (None, f"{_LINE}a late fee"),
            ids["later_due"]: ("", "Ask twice"),
            ids["blank"]: ("", ""),
            ids["noted"]: ("The crew moves on", "Call first\nand more"),
        }
        assert _check(engine, "ck_items_firm_due")[1] is True

        command.upgrade(config, "head")
        notes = dict(_rows(engine, "SELECT id, notes FROM items"))
        assert notes[ids["noted"]] == f"Call first\nand more\n{_LINE}The crew moves on"
        assert notes[ids["cleared"]] == f"{_LINE}a late fee"
        assert notes[ids["later_due"]] == "Ask twice"
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE items, parties, changes CASCADE"))
        engine.dispose()


async def test_a_later_migrations_changes_stay_and_keep_their_channel() -> None:
    """The downgrade reads and deletes only 0034's own changes, and keeps the channel
    ``migration`` while another migration's changes use it."""
    config = alembic_config(get_settings().database.sync_url)
    command.downgrade(config, "0033")
    engine = create_engine(get_settings().database.sync_url)
    try:
        ids, _ = _seed(engine)
        command.upgrade(config, "head")
        other = str(uuid4())
        with engine.begin() as conn:
            conn.execute(text(_OTHER_MIGRATION), {"id": other, "record": ids["noted"]})
        command.downgrade(config, "0033")
        assert ("The crew moves on", "Call first") in {
            r[1:] for r in _rows(engine, _ITEMS)
        }
        assert (other,) in _rows(engine, "SELECT id FROM changes")
        assert "migration" in _check(engine, "ck_changes_channel")[0]
        assert _rows(engine, "SELECT count(*) FROM changes") == [(2,)]
    finally:
        command.upgrade(config, "head")
        with engine.begin() as conn:
            conn.execute(text("TRUNCATE items, parties, changes CASCADE"))
        engine.dispose()
