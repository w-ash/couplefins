"""The change log's narrow reads: the newest applied change per record and field, the
applied changes to one field, and the changes since a time."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from attrs import evolve
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.home import Change, ChangeState
from src.infrastructure.persistence.repositories.home_repository import (
    ChangeRepository,
)
from src.infrastructure.persistence.repositories.person_repository import (
    PersonRepository,
)
from tests.fixtures.factories import ALICE

AT = datetime(2026, 12, 1, 9, tzinfo=UTC)
HOUR = timedelta(hours=1)
A, B = uuid4(), uuid4()


def _change(
    record_id: UUID,
    field: str,
    at: datetime,
    state: ChangeState = "applied",
    kind: str = "item",
) -> Change:
    return Change(
        id=uuid4(),
        at=at,
        actor_kind="person",
        person_id=ALICE.id,
        for_person_id=None,
        token_name=None,
        role=None,
        channel="web",
        record_kind=kind,
        record_id=record_id,
        field=field,
        value_read=None,
        old_value=None,
        new_value="x",
        why="noted",
        source=None,
        state=state,
    )


async def _log(session: AsyncSession, *changes: Change) -> ChangeRepository:
    """The changes, logged in the order given (their ``seq``)."""
    await PersonRepository(session).save(ALICE)
    repo = ChangeRepository(session)
    await repo.add_batch(changes)
    await session.commit()
    return repo


async def test_newest_applied_per_record_and_field(db_session: AsyncSession) -> None:
    first = _change(A, "status", AT)
    # One time, two changes: the one logged later is the newer.
    tied = _change(A, "status", AT + HOUR)
    tied_later = _change(A, "status", AT + HOUR)
    # Newer, but not applied. A held change cannot be logged since 0029.
    undone = _change(A, "status", AT + 2 * HOUR, state="undone")
    settled = evolve(
        _change(A, "status", AT + 2 * HOUR, state="settled"),
        settled_by_person_id=ALICE.id,
        settled_at=AT + 2 * HOUR,
        settled_outcome="applied",
    )
    withdrawn = _change(A, "status", AT + 2 * HOUR, state="withdrawn")
    ref = _change(A, "ref", AT)
    other = _change(B, "status", AT + 3 * HOUR)
    title = _change(B, "title", AT + 4 * HOUR)
    # One write, status then ref: at one time, in the order logged.
    c = uuid4()
    made_status = _change(c, "status", AT + 5 * HOUR)
    made_ref = _change(c, "ref", AT + 5 * HOUR)
    repo = await _log(
        db_session,
        first, tied, tied_later, undone, settled, withdrawn, ref, other, title,
        made_status, made_ref,
    )  # fmt: skip

    found = await repo.newest_applied({"status", "ref"})

    assert [c.id for c in found] == [
        ref.id, tied_later.id, other.id, made_status.id, made_ref.id,
    ]  # fmt: skip


async def test_list_applied_and_list_since(db_session: AsyncSession) -> None:
    old = _change(A, "status", AT)
    undone = _change(A, "status", AT + HOUR, state="undone")
    title = _change(A, "title", AT + HOUR)
    other = _change(B, "status", AT + 2 * HOUR)
    capture = _change(B, "filed_as", AT + 2 * HOUR, kind="capture")
    repo = await _log(db_session, old, undone, title, other, capture)

    applied = await repo.list_applied([A, B], "status")
    assert [c.id for c in applied] == [old.id, other.id]
    assert await repo.list_applied([], "status") == []

    # The time is compared as an instant, from any zone; the bound is included.
    since = (AT + HOUR).astimezone(ZoneInfo("America/New_York"))
    assert [c.id for c in await repo.list_since(since)] == [
        undone.id, title.id, other.id, capture.id,
    ]  # fmt: skip
    assert [c.id for c in await repo.list_since(since, "capture")] == [capture.id]


async def test_newest_applied_of_no_fields_is_none(db_session: AsyncSession) -> None:
    repo = await _log(db_session, _change(A, "status", AT))
    assert await repo.newest_applied([]) == []


async def test_a_whole_second_comes_before_a_fraction_of_it(
    db_session: AsyncSession,
) -> None:
    # Stored as text: "09:00:00+00:00" and "09:00:00.500000+00:00".
    fraction = _change(A, "status", AT + timedelta(microseconds=500_000))
    whole = _change(A, "status", AT)
    repo = await _log(db_session, fraction, whole)

    assert [c.id for c in await repo.newest_applied({"status"})] == [fraction.id]
    assert [c.id for c in await repo.list_since(AT)] == [whole.id, fraction.id]
    assert [c.id for c in await repo.list_since(fraction.at)] == [fraction.id]
