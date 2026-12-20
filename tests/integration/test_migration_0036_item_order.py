"""0036 numbers every group of items 0, 1, 2 in the order the Home pages showed, over
every type and status, so no item is left without a position; it records no change. Its
downgrade takes the projects' positions away and puts the check back."""

from collections.abc import Generator, Mapping
from datetime import UTC, date, datetime
from itertools import groupby
from uuid import UUID, uuid4

import pytest
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from alembic import command
from src.application.use_cases.home.reads import HomeRead, read_home
from src.config.settings import get_settings
from src.domain.entities.home import ITEM_STATUSES, ITEM_TYPES, PRIORITIES, Item
from src.domain.home_order import group_of
from src.infrastructure.persistence.database.db_connection import alembic_config
from src.infrastructure.persistence.repositories.unit_of_work import UnitOfWork

_PROJECT = "project"
_OWNED = {_PROJECT, "decision"}


def _config_url() -> str:
    return get_settings().database.sync_url


class Seed:
    """Rows as they were before 0036."""

    def __init__(self, conn: Connection) -> None:
        self.conn = conn
        self.person = self._insert("persons", name="Alice", password_hash="x")
        self.phase = self._insert("phases", name="Move-in", position=1)
        self.soon = self._insert("phases", name="Soon", position=0)

    def _insert(self, table: str, **row: object) -> str:
        row = {"id": str(uuid4()), **row}
        names = ", ".join(row)
        values = ", ".join(f":{k}" for k in row)
        sql = f"INSERT INTO {table} ({names}) VALUES ({values})"  # ruff: ignore[hardcoded-sql-expression] (fixed names)
        self.conn.execute(text(sql), row)
        return str(row["id"])

    def item(
        self, kind: str, title: str, parent: str | None = None, **fields: object
    ) -> str:
        row: dict[str, object] = {
            "type": kind,
            "title": title,
            "parent_id": parent,
            "status": "open",
            "created_at": "2026-12-12T00:00:00+00:00",
            "owner_person_id": self.person if kind in _OWNED else None,
            "pick": "one" if kind == "decision" else None,
            **fields,
        }
        return self._insert("items", **row)

    def date(self, item: str, kind: str, value: str) -> None:
        self._insert("item_dates", item_id=item, kind=kind, value=value, source="mail")


@pytest.fixture
def engine() -> Generator[Engine]:
    """The database at 0035; at head and empty again after the test."""
    config = alembic_config(_config_url())
    command.downgrade(config, "0035")
    engine = create_engine(_config_url())
    yield engine
    with engine.begin() as conn:
        conn.execute(text("TRUNCATE items, phases, persons, changes CASCADE"))
    engine.dispose()
    command.upgrade(config, "head")


def _upgrade() -> None:
    command.upgrade(alembic_config(_config_url()), "head")


async def _read(session: AsyncSession) -> HomeRead:
    """The home as the app reads it, with no transaction left open."""
    read = await read_home(UnitOfWork(session))
    await session.rollback()
    return read


def _titles(read: HomeRead, parent: UUID | None = None) -> list[str]:
    """The titles in a group by position, the projects' groups one after the other."""
    return [i.title for i, _ in read.outline if i.parent_id == parent]


def _before(read: HomeRead) -> list[str]:
    """The projects in the order the pages gave them before 0036, from the state and
    forecast the app computes."""
    phases = {p.id: n for n, p in enumerate(read.phases)}
    states: Mapping[str, int] = {"underway": 0, "not_started": 1}

    def key(p: Item) -> tuple[object, ...]:
        view = read.views[p.id]
        return (
            phases[p.phase_id] if p.phase_id else len(phases),
            PRIORITIES.index(p.priority) if p.priority else len(PRIORITIES),
            states.get(view.state, 2),
            view.forecast or date.max,
            p.title,
            p.ref,
        )

    projects = (i for i in read.items.values() if i.type == _PROJECT)
    return [p.title for p in sorted(projects, key=key)]


def _seed_projects(seed: Seed) -> None:
    """One group of open projects that differ by state, forecast, and title, with closed
    ones among them, and projects in other groups."""
    for title in ("zebra", "Apple", "apple", "Élan"):
        seed.item(_PROJECT, title)
    for title in ("Twin", "Twin"):
        seed.item(_PROJECT, title)
    done = seed.item(_PROJECT, "A done project", status="done")
    seed.date(seed.item("task", "Swept", done, status="done"), "finish", "2026-01-01")
    held = seed.item(_PROJECT, "A held project", status="on_hold")
    seed.item("task", "Begun", held, status="done")
    soon = seed.item(_PROJECT, "Soon to finish")
    seed.date(seed.item("task", "Near", soon), "finish", "2027-01-10")
    late = seed.item(_PROJECT, "Last to finish")
    for title, day in (("Near", "2027-01-05"), ("Far", "2027-03-01")):
        seed.date(seed.item("task", title, late), "finish", day)
    # Only work that counts sets a forecast: none done, proposed, or not chosen.
    quiet = seed.item(_PROJECT, "Nothing counts")
    seed.date(
        seed.item("task", "Maybe", quiet, status="proposed"), "finish", "2026-12-20"
    )
    colour = seed.item("decision", "Colour", quiet)
    white = seed.item("option", "White", colour)
    seed.date(seed.item("task", "Paint", white), "finish", "2026-12-21")
    chosen = seed.item(_PROJECT, "A chosen option counts")
    pick = seed.item("decision", "Wood", chosen, status="final", decided_by="both")
    oak = seed.item("option", "Oak", pick, status="decided")
    below = seed.item("task", "Order oak", oak)
    seed.date(seed.item("task", "Pay for oak", below), "finish", "2027-01-20")
    begun = seed.item(_PROJECT, "Underway by a date")
    seed.date(seed.item("task", "Dig", begun), "started", "2026-12-01")
    under_done = seed.item(_PROJECT, "Underway by a done step")
    seed.item("task", "Dug", seed.item("task", "Outer", under_done), status="done")
    for phase in (seed.phase, seed.soon, None):
        for priority in ("could", "must", None):
            for title in ("b", "a"):
                seed.item(
                    _PROJECT,
                    f"{title} {phase == seed.soon} {priority}",
                    phase_id=phase,
                    priority=priority,
                )


def test_upgrade_allows_a_project_position(engine: Engine) -> None:
    with engine.begin() as conn:
        seed = Seed(conn)
        refused = pytest.raises(IntegrityError, match="ck_items_position_kind")
        with refused, conn.begin_nested():
            seed.item(_PROJECT, "Fence", position=1)
    _upgrade()
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO items (id, type, title, status, created_at, position) "
                "VALUES (:id, 'project', 'Fence', 'proposed', :at, 1)"
            ),
            {"id": str(uuid4()), "at": datetime.now(UTC).isoformat()},
        )


async def test_upgrade_numbers_projects_in_the_pages_order(
    db_session: AsyncSession, engine: Engine
) -> None:
    with engine.begin() as conn:
        _seed_projects(Seed(conn))
    _upgrade()
    read = await _read(db_session)
    assert _titles(read) == _before(read)
    assert _titles(read)[-16:] == [
        "Underway by a date",
        "Underway by a done step",
        "Soon to finish",
        "A chosen option counts",
        "Last to finish",
        "Apple",
        "Nothing counts",
        "Twin",
        "Twin",
        "a False None",
        "apple",
        "b False None",
        "zebra",
        "Élan",
        "A done project",
        "A held project",
    ]


async def test_upgrade_numbers_steps_by_position_then_created(
    db_session: AsyncSession, engine: Engine
) -> None:
    with engine.begin() as conn:
        seed = Seed(conn)
        fence = seed.item(_PROJECT, "Fence")
        for title, position, created in (
            ("none, later", None, "2026-12-12T00:00:00.500000+00:00"),
            ("none, sooner", None, "2026-12-12T00:00:00+00:00"),
            ("none, soonest by its zone", None, "2026-12-12T01:00:00+02:00"),
            ("tied, later", 4, "2026-12-13T00:00:00+00:00"),
            ("tied, sooner", 4, "2026-12-12T00:00:00+00:00"),
            ("first", 1, "2026-12-14T00:00:00+00:00"),
        ):
            seed.item("task", title, fence, position=position, created_at=created)
    _upgrade()
    read = await _read(db_session)
    assert _titles(read, UUID(fence)) == [
        "first",
        "tied, sooner",
        "tied, later",
        "none, soonest by its zone",
        "none, sooner",
        "none, later",
    ]


# The statuses each type can have, as the database and ``Item`` allow them.
_STATUSES = {
    "project": ITEM_STATUSES[:5],
    "task": ITEM_STATUSES[:5],
    "option": ("open", "dropped", "decided", "proposed"),
    "decision": ("proposed", "open", "on_hold", "dropped", "decided", "final"),
}


async def test_upgrade_leaves_no_item_of_any_type_or_status_without_a_position(
    db_session: AsyncSession, engine: Engine
) -> None:
    with engine.begin() as conn:
        seed = Seed(conn)
        fence = seed.item(_PROJECT, "Fence", phase_id=seed.phase, priority="must")
        colour = seed.item("decision", "Colour", fence)
        above = {"project": None, "option": colour, "task": fence, "decision": fence}
        for kind, statuses in _STATUSES.items():
            for status in statuses:
                seed.item(kind, f"{kind} {status}", above[kind], status=status)
            seed.item(
                kind, f"{kind} merged", above[kind], status="merged",
                merged_into_id=colour,
            )  # fmt: skip
        seed.item(_PROJECT, "No priority", phase_id=seed.phase)
        seed.item(_PROJECT, "No phase", priority="must")
    _upgrade()
    items = list((await _read(db_session)).items.values())
    assert {i.type for i in items} == set(ITEM_TYPES)
    assert {i.status for i in items} == set(ITEM_STATUSES)
    assert [i.title for i in items if i.position is None] == []
    keyed = sorted(items, key=lambda i: str(group_of(i)))
    for group, members in groupby(keyed, key=lambda i: str(group_of(i))):
        found = sorted(i.position or 0 for i in members)
        assert found == list(range(len(found))), group


async def test_upgrade_records_no_change(
    db_session: AsyncSession, engine: Engine
) -> None:
    before = str(uuid4())
    with engine.begin() as conn:
        _seed_projects(Seed(conn))
        conn.execute(
            text(
                "INSERT INTO changes (id, at, actor_kind, channel, record_kind, "
                "record_id, field, why, state) VALUES (:id, :at, 'person', 'web', "
                "'item', :id, 'title', 'Renamed', 'applied')"
            ),
            {"id": before, "at": "2026-12-18T00:00:00+00:00"},
        )
    _upgrade()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT id FROM changes")).all() == [(before,)]
    assert await UnitOfWork(db_session).changes.newest_id() == before
    await db_session.rollback()


def test_downgrade_nulls_project_positions_and_restores_the_check(
    engine: Engine,
) -> None:
    with engine.begin() as conn:
        seed = Seed(conn)
        fence = seed.item(_PROJECT, "Fence")
        for title in ("Posts", "Rails"):
            seed.item("task", title, fence)
    _upgrade()
    command.downgrade(alembic_config(_config_url()), "0035")
    with engine.connect() as conn:
        rows = conn.execute(text("SELECT title, position FROM items")).all()
        check = conn.execute(
            text(
                "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
                "WHERE conname = 'ck_items_position_kind'"
            )
        ).scalar_one()
    assert {tuple(r) for r in rows} == {("Fence", None), ("Posts", 0), ("Rails", 1)}
    assert "parent_id IS NOT NULL" in check
