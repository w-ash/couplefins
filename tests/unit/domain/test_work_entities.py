from datetime import UTC, date, datetime
from uuid import uuid4

from attrs import evolve
import pytest

from src.domain.entities.work import (
    PriorityList,
    TrackerChange,
    WorkLink,
    check_agent_label,
    format_ref,
    parse_ref,
)
from src.domain.exceptions import ValidationError
from tests.fixtures.factories import make_work_item

NOW = datetime(2026, 12, 10, tzinfo=UTC)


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
        make_work_item(**changes)


def test_decision_with_firm_due_needs_fallback() -> None:
    with pytest.raises(ValueError, match="fallback"):
        make_work_item(
            type="decision",
            pick="any",
            owner_person_id=uuid4(),
            firm_due=date(2027, 1, 1),
            firm_due_set_by_party_id=uuid4(),
            miss_cost="the slot",
        )


def test_proposed_project_needs_no_owner() -> None:
    assert (
        make_work_item(
            type="project", parent_id=None, status="proposed"
        ).owner_person_id
        is None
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


AGENT_CHANGE = TrackerChange(
    id=uuid4(),
    at=NOW,
    actor_kind="agent",
    person_id=None,
    for_person_id=None,
    token_name="agents",
    role="agent-write",
    channel="mcp",
    record_table="work_items",
    record_id=uuid4(),
    field="status",
    value_read=None,
    old_value="open",
    new_value="done",
    why="x",
    source="photo",
    state="applied",
)


def change(**kw: object) -> TrackerChange:
    return evolve(AGENT_CHANGE, **kw)


class TestAgentLabel:
    @pytest.mark.parametrize(
        ("raw", "label"),
        [
            (None, None),
            ("", None),
            ("   ", None),
            (" morning-check ", "morning-check"),
            ("Writer 2.b_x", "Writer 2.b_x"),
            ("a" * 40, "a" * 40),
        ],
    )
    def test_accepted(self, raw: object, label: str | None) -> None:
        assert check_agent_label(raw) == label

    @pytest.mark.parametrize(
        "raw", ["a" * 41, "-lead", "who/what", "tab\tlabel", "émile", 7, False, ["a"]]
    )
    def test_refused(self, raw: object) -> None:
        with pytest.raises(ValidationError, match="agent_label"):
            check_agent_label(raw)

    def test_only_an_agents_change_has_one(self) -> None:
        with pytest.raises(ValueError, match="agent label"):
            change(actor_kind="person", source=None, agent_label="x")

    def test_author_names_the_label_as_self_declared(self) -> None:
        assert change().author(None) == "agents"
        labelled = change(agent_label="morning-check")
        assert labelled.author(None) == "agents (self-declared: morning-check)"
        assert labelled.author("Alice") == "Alice"
        assert change(token_name=None).author(None) == "agent"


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
