from datetime import UTC, date, datetime
from uuid import uuid4

from attrs import evolve
import pytest

from src.domain.entities.home import (
    Blocker,
    Change,
    Item,
    Party,
    Phase,
    Place,
    ancestors,
    by_write,
    check_agent_label,
    check_fallback,
    check_parent,
    descendants,
    finished_phases,
    format_ref,
    makes_record,
    named_record,
    owner_of,
    parse_ref,
    people_of,
    proposes,
)
from src.domain.exceptions import NotFoundError, ValidationError
from tests.fixtures.factories import make_item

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
        make_item(**changes)


def test_decision_with_firm_due_needs_fallback() -> None:
    with pytest.raises(ValueError, match="fallback"):
        make_item(
            type="decision",
            pick="any",
            owner_person_id=uuid4(),
            firm_due=date(2027, 1, 1),
            firm_due_set_by_party_id=uuid4(),
        )


_DECISION = {"type": "decision", "pick": "one", "owner_person_id": uuid4()}


@pytest.mark.parametrize(
    ("changes", "resolved"),
    [
        ({"status": "open"}, False),
        ({"status": "on_hold"}, False),
        ({"status": "proposed"}, False),
        ({"status": "done"}, True),
        ({"status": "dropped"}, True),
        ({"status": "merged", "merged_into_id": uuid4()}, True),
        (_DECISION, False),
        (_DECISION | {"status": "decided"}, True),
        (_DECISION | {"status": "final"}, True),
        ({"type": "option"}, False),
        ({"type": "option", "status": "decided"}, True),
        ({"type": "option", "status": "dropped"}, True),
    ],
    ids=[
        "open",
        "on hold",
        "proposed",
        "done",
        "dropped",
        "merged",
        "open decision",
        "decided decision",
        "final decision",
        "pending option",
        "chosen option",
        "option not chosen",
    ],
)
def test_an_item_is_resolved_once_nothing_is_left_to_do_or_decide(
    changes: dict[str, object], resolved: bool
) -> None:
    assert make_item(**changes).is_resolved is resolved


def test_proposed_project_needs_no_owner() -> None:
    assert (
        make_item(type="project", parent_id=None, status="proposed").owner_person_id
        is None
    )


def test_refs() -> None:
    assert format_ref(142) == "W-142"
    assert parse_ref("w-142") == 142
    assert parse_ref("142") == 142
    assert parse_ref("AC-142") is None


class TestTree:
    """Project P holds tasks A and B; A holds A1, B holds B1 (refs out of order)."""

    p = make_item(type="project", parent_id=None, owner_person_id=uuid4(), ref=1)
    a = make_item(parent_id=p.id, ref=2)
    b = make_item(parent_id=p.id, ref=3)
    b1 = make_item(parent_id=b.id, ref=4)
    a1 = make_item(parent_id=a.id, ref=5)
    items = (p, a, b, b1, a1)

    def test_descendants_read_as_an_outline(self) -> None:
        assert descendants(self.p.id, self.items) == [self.a, self.a1, self.b, self.b1]
        assert descendants(self.a1.id, self.items) == []

    def test_ancestors_nearest_first_and_owner_from_above(self) -> None:
        by_id = {i.id: i for i in self.items}
        assert ancestors(self.a1, by_id) == [self.a, self.p]
        assert owner_of(self.a1, by_id) == self.p.owner_person_id

    def test_ancestors_stop_at_a_loop(self) -> None:
        x = make_item()
        y = make_item(parent_id=x.id)
        x = evolve(x, parent_id=y.id)
        assert ancestors(x, {x.id: x, y.id: y}) == [y]


def test_parent_suits_the_type() -> None:
    decision = make_item(type="decision", pick="one", owner_person_id=uuid4())
    check_parent("option", decision)
    check_parent("project", None)
    with pytest.raises(ValueError, match="option sits under a decision"):
        check_parent("option", make_item())
    with pytest.raises(ValueError, match="project has no parent"):
        check_parent("task", None)


def test_fallback_is_one_of_its_own_options() -> None:
    decision = make_item(type="decision", pick="one", owner_person_id=uuid4())
    option = make_item(type="option", parent_id=decision.id)
    with_fallback = evolve(decision, fallback_option_id=option.id)
    check_fallback(with_fallback, option)
    check_fallback(decision, None)
    for wrong in (None, make_item(type="option"), evolve(option, type="task")):
        with pytest.raises(ValueError, match="own options"):
            check_fallback(with_fallback, wrong)


def test_people_of_a_party() -> None:
    alice, bob = uuid4(), uuid4()
    both = Party(id=uuid4(), name="Alice and Bob", kind="group")
    members = [
        Party(
            id=uuid4(), name="Bob", kind="person", person_id=bob, member_of_id=both.id
        ),
        Party(
            id=uuid4(),
            name="Alice",
            kind="person",
            person_id=alice,
            member_of_id=both.id,
        ),
    ]
    assert people_of(members[0], members) == [bob]
    assert people_of(both, members) == sorted([alice, bob], key=str)
    assert people_of(Party(id=uuid4(), name="A firm", kind="firm"), members) == []


def test_link_cannot_block_itself() -> None:
    i = uuid4()
    with pytest.raises(ValueError, match="block itself"):
        Blocker(
            id=uuid4(),
            item_id=i,
            blocker_id=i,
            added_change_id=None,
            ended_change_id=None,
        )


@pytest.mark.parametrize(
    ("kind", "source", "why"), [("person", None, " "), ("agent", None, "x")]
)
def test_change_needs_why_and_agent_source(
    kind: str, source: str | None, why: str
) -> None:
    with pytest.raises(ValueError):
        Change(
            id=uuid4(),
            at=NOW,
            actor_kind=kind,  # type: ignore[arg-type]
            person_id=None,
            for_person_id=None,
            token_name=None,
            role=None,
            channel="web",
            record_kind="item",
            record_id=uuid4(),
            field="title",
            value_read=None,
            old_value=None,
            new_value="x",
            why=why,
            source=source,
            state="applied",
        )


AGENT_CHANGE = Change(
    id=uuid4(),
    at=NOW,
    actor_kind="agent",
    person_id=None,
    for_person_id=None,
    token_name="agents",
    role="agent-write",
    channel="mcp",
    record_kind="item",
    record_id=uuid4(),
    field="status",
    value_read=None,
    old_value="open",
    new_value="done",
    why="x",
    source="photo",
    state="applied",
)


def change(**kw: object) -> Change:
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


def test_home_tables_have_no_money_column() -> None:
    """Rule 9: the home records store no figures."""
    from sqlalchemy import Numeric

    from src.infrastructure.persistence.models import home_models

    money_words = (
        "amount",
        "budget",
        "price",
        "spent",
        "paid",
        "committed",
        "forecast",
    )
    for model in vars(home_models).values():
        table = getattr(model, "__table__", None)
        if table is None:
            continue
        for column in table.columns:
            assert not isinstance(column.type, Numeric), f"{table.name}.{column.name}"
            assert not any(w in column.name for w in money_words), (
                f"{table.name}.{column.name}"
            )


def test_changes_group_by_write_and_a_write_that_sets_the_ref_makes_its_record() -> (
    None
):
    """One write records its changes at one time, by one actor, on one record."""
    item = uuid4()

    def on_item(field: str, **more: object) -> Change:
        return change(id=uuid4(), record_id=item, field=field, **more)

    made = [on_item("ref", old_value=None), on_item("title", old_value=None)]
    later = [on_item("status", at=NOW.replace(hour=1))]
    other_token = [on_item("lead_time_days", token_name="sorter")]
    writes = by_write([*made, *later, *other_token])
    assert writes == [tuple(made), tuple(later), tuple(other_token)]
    assert [makes_record(w) for w in writes] == [True, False, False]


@pytest.mark.parametrize(
    ("made", "status", "expected"),
    [(True, "proposed", True), (True, "open", False), (False, "proposed", False)],
)
def test_only_a_write_that_makes_its_item_proposed_proposes(
    made: bool, status: str, expected: bool
) -> None:
    """A write that made its item as Proposed is a proposal; a made open item and a
    later move to Proposed are agent changes."""
    item = uuid4()
    write = (
        change(
            id=uuid4(), record_id=item, field="ref", old_value=None if made else "W-1"
        ),
        change(id=uuid4(), record_id=item, field="status", new_value=status),
    )
    assert proposes(write) is expected


class TestNamedRecord:
    """An agent names a party or place by its id, name, or other name."""

    kitchen = Place(id=uuid4(), name="Kitchen", other_names=("Cookhouse",))
    garden = Place(id=uuid4(), name="Garden")

    @pytest.mark.parametrize("key", ["Kitchen", " kitchen ", "COOKHOUSE"])
    def test_a_name_or_other_name_finds_the_record(self, key: str) -> None:
        assert named_record([self.kitchen, self.garden], key, "place") is self.kitchen

    def test_an_id_finds_the_record(self) -> None:
        places = [self.kitchen, self.garden]
        assert named_record(places, str(self.garden.id), "place") is self.garden

    def test_no_match_is_not_found(self) -> None:
        with pytest.raises(NotFoundError, match="No place Attic"):
            named_record([self.kitchen], "Attic", "place")

    def test_a_shared_name_asks_for_the_id(self) -> None:
        twin = Place(id=uuid4(), name="Cookhouse")
        with pytest.raises(
            ValidationError, match="2 records are named cookhouse: give the place's id"
        ):
            named_record([self.kitchen, twin], "cookhouse", "place")


class TestOrder:
    """Only a project has a phase and a priority; only an item under another has a
    position."""

    project = Item(
        id=uuid4(),
        ref=1,
        type="project",
        title="Fence",
        parent_id=None,
        status="proposed",
        created_at=datetime.now(UTC),
    )

    def test_a_project_takes_a_phase_and_priority(self) -> None:
        assert (
            evolve(self.project, phase_id=uuid4(), priority="must").priority == "must"
        )

    @pytest.mark.parametrize(
        ("changes", "message"),
        [
            ({"position": 1}, "Only an item under another has a position"),
            (
                {"type": "task", "parent_id": uuid4(), "priority": "could"},
                "Only a project has a phase",
            ),
            (
                {"type": "task", "parent_id": uuid4(), "phase_id": uuid4()},
                "Only a project has a phase",
            ),
            ({"type": "task", "parent_id": uuid4(), "position": -1}, "0 to"),
        ],
    )
    def test_a_field_that_does_not_fit_is_refused(
        self, changes: dict[str, object], message: str
    ) -> None:
        with pytest.raises(ValueError, match=message):
            evolve(self.project, **changes)

    def test_a_phase_needs_a_name_and_a_place_in_the_order(self) -> None:
        with pytest.raises(ValueError, match="needs a name"):
            Phase(id=uuid4(), name=" ", position=0)
        with pytest.raises(ValueError, match="0 to"):
            Phase(id=uuid4(), name="Phase A", position=2**31)

    def test_a_phase_ends_on_or_after_it_starts(self) -> None:
        day = date(2027, 3, 1)
        assert Phase(id=uuid4(), name="A", position=0, starts_on=day, ends_on=day)
        assert Phase(id=uuid4(), name="A", position=0, ends_on=day)
        with pytest.raises(ValueError, match="ends on or after"):
            Phase(
                id=uuid4(),
                name="A",
                position=0,
                starts_on=day,
                ends_on=date(2027, 2, 28),
            )


@pytest.mark.parametrize(
    ("statuses", "finished"),
    [
        (("done",), True),
        (("done", "dropped"), True),
        (("done", "on_hold"), False),
        (("done", "proposed"), False),
        (("open",), False),
    ],
)
def test_a_phase_is_finished_when_each_of_its_projects_is_closed(
    statuses: tuple[str, ...], finished: bool
) -> None:
    phase = uuid4()
    projects = [
        make_item(
            type="project", parent_id=None, phase_id=phase, status=status,
            owner_person_id=uuid4(),
        )
        for status in statuses
    ]  # fmt: skip
    assert (phase in finished_phases(projects)) is finished


def test_a_phase_no_project_names_is_not_finished() -> None:
    assert finished_phases([make_item()]) == frozenset()


def test_a_party_does_not_merge_into_itself() -> None:
    party_id = uuid4()
    with pytest.raises(ValueError, match="into another party"):
        Party(id=party_id, name="Oak", kind="firm", merged_into_id=party_id)
