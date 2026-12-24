"""The database refuses a bad home row from any write path: one test per named
CHECK in migration 0021, each inserting with raw SQL so no app code stands in the way.

Postgres checks a row's CHECKs before its foreign keys, so made-up ids are fine here:
the refusal named is the CHECK's.
"""

from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.interface.api.error_handling import constraint_message

AT = "2026-12-01T00:00:00+00:00"
PROJECT_ID = str(uuid4())


def _project(**overrides: Any) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "type": "project",
        "title": "Paint the fence",
        "parent_id": None,
        "status": "proposed",
        "created_at": AT,
        **overrides,
    }


def _task(**overrides: Any) -> dict[str, Any]:
    return _project(type="task", title="Buy paint", parent_id=PROJECT_ID) | overrides


def _decision(**overrides: Any) -> dict[str, Any]:
    return (
        _project(
            type="decision", title="Which colour", parent_id=PROJECT_ID, pick="one"
        )
        | overrides
    )


def _change(**overrides: Any) -> dict[str, Any]:
    return {
        "id": str(uuid4()),
        "at": AT,
        "actor_kind": "person",
        "channel": "web",
        "record_kind": "item",
        "record_id": PROJECT_ID,
        "field": "title",
        "why": "Renamed",
        "state": "applied",
        **overrides,
    }


async def _insert(session: AsyncSession, table: str, row: dict[str, Any]) -> None:
    cols = ", ".join(row)
    params = ", ".join(f":{c}" for c in row)
    sql = f"INSERT INTO {table} ({cols}) VALUES ({params})"  # ruff: ignore[suspicious-sql-string-construction] (test tables and columns)
    await session.execute(text(sql), row)


async def _insert_project(session: AsyncSession) -> None:
    await _insert(session, "items", _project(id=PROJECT_ID))


_OWN_ID = str(uuid4())

# (constraint, table, bad row)
CASES: list[tuple[str, str, dict[str, Any]]] = [
    ("ck_items_type", "items", _task(type="epic")),
    ("ck_items_status", "items", _task(status="started")),
    ("ck_items_title", "items", _project(title="   ")),
    ("ck_items_parent", "items", _task(parent_id=None)),
    ("ck_items_parent", "items", _project(parent_id=PROJECT_ID)),
    ("ck_items_owner_kind", "items", _task(owner_person_id=str(uuid4()))),
    ("ck_items_owner", "items", _project(status="open")),
    ("ck_items_owner", "items", _decision(status="on_hold")),
    ("ck_items_firm_due", "items", _task(firm_due="2027-01-01")),
    ("ck_items_firm_due", "items", _task(firm_due_set_by_party_id=str(uuid4()))),
    ("ck_items_waiting", "items", _task(asked_on="2026-11-01")),
    (
        "ck_items_waiting",
        "items",
        _task(waiting_on_party_id=str(uuid4())),
    ),
    ("ck_items_pick", "items", _task(pick="one")),
    ("ck_items_pick", "items", _decision(pick=None)),
    ("ck_items_pick", "items", _decision(pick="all")),
    (
        "ck_items_fallback",
        "items",
        _decision(firm_due="2027-01-01", firm_due_set_by_party_id=str(uuid4())),
    ),
    ("ck_items_decision_status", "items", _task(status="final")),
    ("ck_items_decision_status", "items", _task(status="decided")),
    ("ck_items_merged", "items", _task(status="merged")),
    ("ck_items_merged", "items", _task(merged_into_id=PROJECT_ID)),
    ("ck_items_shared_with", "items", _task(shared_with="everyone")),
    ("ck_items_lead_time", "items", _task(lead_time_days=-1)),
    ("ck_items_phase_kind", "items", _task(priority="must")),
    ("ck_items_priority", "items", _project(priority="soon")),
    ("ck_items_position", "items", _task(position=-1)),
    (
        "ck_parties_name",
        "parties",
        {"id": str(uuid4()), "name": " ", "kind": "firm"},
    ),
    (
        "ck_parties_kind",
        "parties",
        {"id": str(uuid4()), "name": "Bob's Paints", "kind": "robot"},
    ),
    (
        "ck_parties_merged_into",
        "parties",
        {
            "id": _OWN_ID,
            "name": "Bob's Paints",
            "kind": "firm",
            "merged_into_id": _OWN_ID,
        },
    ),
    ("ck_places_name", "places", {"id": str(uuid4()), "name": ""}),
    (
        "ck_places_not_own_part",
        "places",
        {"id": _OWN_ID, "name": "Garden", "part_of_id": _OWN_ID},
    ),
    ("ck_changes_actor_kind", "changes", _change(actor_kind="robot")),
    ("ck_changes_channel", "changes", _change(channel="fax")),
    ("ck_changes_state", "changes", _change(state="pending")),
    ("ck_changes_state", "changes", _change(state="held")),
    (
        "ck_phases_span",
        "phases",
        {
            "id": str(uuid4()),
            "name": "Phase A",
            "position": 0,
            "starts_on": "2027-03-01",
            "ends_on": "2027-02-28",
        },
    ),
    (
        "ck_item_dates_kind",
        "item_dates",
        {"id": str(uuid4()), "item_id": PROJECT_ID, "kind": "due"},
    ),
    (
        "ck_item_former_ids_value",
        "item_former_ids",
        {"former_id": "  ", "item_id": PROJECT_ID},
    ),
    (
        "ck_item_blockers_not_self",
        "item_blockers",
        {"id": str(uuid4()), "item_id": PROJECT_ID, "blocker_id": PROJECT_ID},
    ),
]


@pytest.mark.parametrize(
    ("constraint", "table", "row"),
    CASES,
    ids=[f"{c}-{n}" for n, (c, _, _) in enumerate(CASES)],
)
async def test_database_refuses_bad_row(
    db_session: AsyncSession, constraint: str, table: str, row: dict[str, Any]
) -> None:
    await _insert_project(db_session)
    with pytest.raises(IntegrityError) as refused:
        await _insert(db_session, table, row)
    assert constraint in str(refused.value.orig)


async def test_good_rows_are_accepted(db_session: AsyncSession) -> None:
    """The base rows the cases bend are themselves valid, so each refusal is its rule's."""
    await _insert_project(db_session)
    await _insert(db_session, "items", _task())
    await _insert(db_session, "items", _decision())
    await _insert(db_session, "changes", _change())
    await db_session.commit()


async def test_duplicate_former_id_is_refused(db_session: AsyncSession) -> None:
    await _insert_project(db_session)
    other = _task()
    await _insert(db_session, "items", other)
    await _insert(
        db_session,
        "item_former_ids",
        {"former_id": "AC-1", "item_id": PROJECT_ID},
    )
    with pytest.raises(IntegrityError) as refused:
        await _insert(
            db_session,
            "item_former_ids",
            {"former_id": "AC-1", "item_id": other["id"]},
        )
    assert "item_former_ids_pkey" in str(refused.value.orig)


async def test_change_with_empty_why_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError) as refused:
        await _insert(db_session, "changes", _change(why="  "))
    assert "ck_changes_why" in str(refused.value.orig)


@pytest.mark.parametrize("source", [None, "", "   "])
async def test_agent_change_without_source_is_refused(
    db_session: AsyncSession, source: str | None
) -> None:
    with pytest.raises(IntegrityError) as refused:
        await _insert(
            db_session,
            "changes",
            _change(actor_kind="agent", channel="mcp", source=source),
        )
    assert "ck_changes_agent_source" in str(refused.value.orig)


async def test_agent_change_with_source_is_accepted(db_session: AsyncSession) -> None:
    await _insert(
        db_session,
        "changes",
        _change(actor_kind="agent", channel="mcp", source="email of 2026-11-30"),
    )
    await db_session.commit()


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (_project(status="open"), "An open project or decision needs an owner"),
        (
            _task(owner_person_id=str(uuid4())),
            "Only projects and decisions have an owner",
        ),
    ],
    ids=["ck_items_owner", "ck_items_owner_kind"],
)
async def test_a_refusal_names_its_own_constraint_in_plain_words(
    db_session: AsyncSession, row: dict[str, Any], message: str
) -> None:
    """ck_items_owner is a prefix of ck_items_owner_kind; each gets its own words."""
    await _insert_project(db_session)
    with pytest.raises(IntegrityError) as refused:
        await _insert(db_session, "items", row)
    assert constraint_message(refused.value) == message
