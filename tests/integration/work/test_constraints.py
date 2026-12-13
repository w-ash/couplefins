"""The database refuses a bad tracker row from any write path: one test per named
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
        "record_table": "work_items",
        "record_id": PROJECT_ID,
        "field": "title",
        "why": "Renamed",
        "state": "applied",
        **overrides,
    }


async def _insert(session: AsyncSession, table: str, row: dict[str, Any]) -> None:
    cols = ", ".join(row)
    params = ", ".join(f":{c}" for c in row)
    sql = f"INSERT INTO {table} ({cols}) VALUES ({params})"  # ruff: ignore[hardcoded-sql-expression] (test tables and columns)
    await session.execute(text(sql), row)


async def _insert_project(session: AsyncSession) -> None:
    await _insert(session, "work_items", _project(id=PROJECT_ID))


_PLACE_ID = str(uuid4())

# (constraint, table, bad row)
CASES: list[tuple[str, str, dict[str, Any]]] = [
    ("ck_work_items_type", "work_items", _task(type="epic")),
    ("ck_work_items_status", "work_items", _task(status="started")),
    ("ck_work_items_title", "work_items", _project(title="   ")),
    ("ck_work_items_parent", "work_items", _task(parent_id=None)),
    ("ck_work_items_parent", "work_items", _project(parent_id=PROJECT_ID)),
    ("ck_work_items_owner_kind", "work_items", _task(owner_person_id=str(uuid4()))),
    ("ck_work_items_owner", "work_items", _project(status="open")),
    ("ck_work_items_owner", "work_items", _decision(status="on_hold")),
    ("ck_work_items_firm_due", "work_items", _task(firm_due="2027-01-01")),
    (
        "ck_work_items_firm_due",
        "work_items",
        _task(firm_due="2027-01-01", firm_due_set_by_party_id=str(uuid4())),
    ),
    ("ck_work_items_waiting", "work_items", _task(asked_on="2026-11-01")),
    (
        "ck_work_items_waiting",
        "work_items",
        _task(waiting_on_party_id=str(uuid4())),
    ),
    ("ck_work_items_pick", "work_items", _task(pick="one")),
    ("ck_work_items_pick", "work_items", _decision(pick=None)),
    ("ck_work_items_pick", "work_items", _decision(pick="all")),
    (
        "ck_work_items_fallback",
        "work_items",
        _decision(
            firm_due="2027-01-01",
            firm_due_set_by_party_id=str(uuid4()),
            miss_cost="The quote lapses",
        ),
    ),
    ("ck_work_items_decision_status", "work_items", _task(status="final")),
    ("ck_work_items_decision_status", "work_items", _task(status="decided")),
    ("ck_work_items_merged", "work_items", _task(status="merged")),
    ("ck_work_items_merged", "work_items", _task(merged_into_id=PROJECT_ID)),
    ("ck_work_items_shared_with", "work_items", _task(shared_with="everyone")),
    ("ck_work_items_lead_time", "work_items", _task(lead_time_days=-1)),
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
    ("ck_places_name", "places", {"id": str(uuid4()), "name": ""}),
    (
        "ck_places_not_own_part",
        "places",
        {"id": _PLACE_ID, "name": "Garden", "part_of_id": _PLACE_ID},
    ),
    ("ck_tracker_changes_actor_kind", "tracker_changes", _change(actor_kind="robot")),
    ("ck_tracker_changes_channel", "tracker_changes", _change(channel="fax")),
    ("ck_tracker_changes_state", "tracker_changes", _change(state="pending")),
    ("ck_tracker_changes_state", "tracker_changes", _change(state="held")),
    (
        "ck_work_phases_span",
        "work_phases",
        {
            "id": str(uuid4()),
            "name": "Phase A",
            "position": 0,
            "starts_on": "2027-03-01",
            "ends_on": "2027-02-28",
        },
    ),
    (
        "ck_work_item_dates_kind",
        "work_item_dates",
        {"id": str(uuid4()), "item_id": PROJECT_ID, "kind": "due"},
    ),
    (
        "ck_work_item_former_ids_value",
        "work_item_former_ids",
        {"former_id": "  ", "item_id": PROJECT_ID},
    ),
    (
        "ck_work_links_not_self",
        "work_links",
        {"id": str(uuid4()), "item_id": PROJECT_ID, "blocker_id": PROJECT_ID},
    ),
    (
        "ck_priority_list_steps_text",
        "priority_list_steps",
        {"id": str(uuid4()), "list_id": str(uuid4()), "position": 1, "text": " "},
    ),
    (
        "ck_tracker_import_keys_kind",
        "tracker_import_keys",
        {
            "kind": "budgets",
            "key": "B1",
            "record_id": PROJECT_ID,
            "imported_at": AT,
        },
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
    await _insert(db_session, "work_items", _task())
    await _insert(db_session, "work_items", _decision())
    await _insert(db_session, "tracker_changes", _change())
    await db_session.commit()


async def test_duplicate_former_id_is_refused(db_session: AsyncSession) -> None:
    await _insert_project(db_session)
    other = _task()
    await _insert(db_session, "work_items", other)
    await _insert(
        db_session,
        "work_item_former_ids",
        {"former_id": "AC-1", "item_id": PROJECT_ID},
    )
    with pytest.raises(IntegrityError) as refused:
        await _insert(
            db_session,
            "work_item_former_ids",
            {"former_id": "AC-1", "item_id": other["id"]},
        )
    assert "work_item_former_ids_pkey" in str(refused.value.orig)


async def test_change_with_empty_why_is_refused(db_session: AsyncSession) -> None:
    with pytest.raises(IntegrityError) as refused:
        await _insert(db_session, "tracker_changes", _change(why="  "))
    assert "ck_tracker_changes_why" in str(refused.value.orig)


@pytest.mark.parametrize("source", [None, "", "   "])
async def test_agent_change_without_source_is_refused(
    db_session: AsyncSession, source: str | None
) -> None:
    with pytest.raises(IntegrityError) as refused:
        await _insert(
            db_session,
            "tracker_changes",
            _change(actor_kind="agent", channel="mcp", source=source),
        )
    assert "ck_tracker_changes_agent_source" in str(refused.value.orig)


async def test_agent_change_with_source_is_accepted(db_session: AsyncSession) -> None:
    await _insert(
        db_session,
        "tracker_changes",
        _change(actor_kind="agent", channel="mcp", source="email of 2026-11-30"),
    )
    await db_session.commit()
