from datetime import UTC, date, datetime
from uuid import uuid4

import pytest

from src.domain.entities.work import (
    PriorityList,
    TrackerChange,
    WorkItem,
    WorkLink,
    format_ref,
    parse_ref,
)

NOW = datetime(2026, 12, 10, tzinfo=UTC)


def make(**kw: object) -> WorkItem:
    fields: dict[str, object] = {
        "id": uuid4(),
        "ref": 7,
        "type": "task",
        "title": "Paint",
        "parent_id": uuid4(),
        "status": "open",
        "created_at": NOW,
    }
    fields.update(kw)
    return WorkItem(**fields)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"title": " "}, "title"),
        ({"type": "project"}, "project has no parent"),
        ({"parent_id": None}, "every other item"),
        ({"owner_person_id": uuid4()}, "Only projects and decisions"),
        ({"type": "project", "parent_id": None}, "needs an owner"),
        ({"firm_due": date(2027, 1, 1)}, "firm due"),
        ({"waiting_on_party_id": uuid4()}, "date they were asked"),
        ({"type": "decision", "owner_person_id": uuid4()}, "pick"),
        ({"pick": "one"}, "pick"),
        ({"status": "final"}, "Only a decision is final"),
        ({"status": "decided"}, "decision or option"),
        ({"status": "merged"}, "merged into"),
        ({"lead_time_days": -1}, "Lead time"),
    ],
)
def test_rules_refuse_a_bad_item(changes: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        make(**changes)


def test_decision_with_firm_due_needs_fallback() -> None:
    with pytest.raises(ValueError, match="fallback"):
        make(
            type="decision",
            pick="any",
            owner_person_id=uuid4(),
            firm_due=date(2027, 1, 1),
            firm_due_set_by_party_id=uuid4(),
            miss_cost="the slot",
        )


def test_proposed_project_needs_no_owner() -> None:
    assert (
        make(type="project", parent_id=None, status="proposed").owner_person_id is None
    )


def test_refs() -> None:
    assert format_ref(142) == "W-142"
    assert parse_ref("w-142") == 142
    assert parse_ref("142") == 142
    assert parse_ref("AC-142") is None


def test_link_cannot_block_itself() -> None:
    i = uuid4()
    with pytest.raises(ValueError, match="block itself"):
        WorkLink(
            id=uuid4(),
            item_id=i,
            blocker_id=i,
            added_change_id=None,
            ended_change_id=None,
        )


def test_priority_list_needs_steps() -> None:
    with pytest.raises(ValueError, match="at least one step"):
        PriorityList(id=uuid4(), writer_person_id=uuid4(), written_at=NOW, steps=())


@pytest.mark.parametrize(
    ("kind", "source", "why"), [("person", None, " "), ("agent", None, "x")]
)
def test_change_needs_why_and_agent_source(
    kind: str, source: str | None, why: str
) -> None:
    with pytest.raises(ValueError):
        TrackerChange(
            id=uuid4(),
            at=NOW,
            actor_kind=kind,  # type: ignore[arg-type]
            person_id=None,
            for_person_id=None,
            token_name=None,
            role=None,
            channel="web",
            record_table="work_items",
            record_id=uuid4(),
            field="title",
            value_read=None,
            old_value=None,
            new_value="x",
            why=why,
            source=source,
            state="applied",
        )


def test_tracker_tables_have_no_money_column() -> None:
    """Rule 9: the tracker stores no figures."""
    from sqlalchemy import Numeric

    from src.infrastructure.persistence.models import work_models

    money_words = (
        "amount",
        "budget",
        "price",
        "spent",
        "paid",
        "committed",
        "forecast",
    )
    for model in vars(work_models).values():
        table = getattr(model, "__table__", None)
        if table is None:
            continue
        for column in table.columns:
            assert not isinstance(column.type, Numeric), f"{table.name}.{column.name}"
            assert not any(w in column.name for w in money_words), (
                f"{table.name}.{column.name}"
            )
