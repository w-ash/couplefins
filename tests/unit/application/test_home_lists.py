"""The Home lists' words, keys, sorts, and groups, as the list screens draw them."""

from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from typing import Any
from unittest.mock import AsyncMock
from uuid import uuid4

import attrs
import pytest

from src.application.use_cases._shared.home_writes import (
    Actor,
    ChangeRecorder,
    WriteContext,
    apply_item_changes,
)
from src.application.use_cases.home.cells import HEALTH, Sheet, day_cell
from src.application.use_cases.home.history import ReviewedWrite, read_words
from src.application.use_cases.home.lists import (
    DASH,
    decision_spec,
    project_spec,
    step_adds,
    task_row,
    task_spec,
)
from src.application.use_cases.home.pages import (
    Scope,
    home_list,
    home_pickers,
    needs_you,
)
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.home.record import item_record, party_record
from src.application.use_cases.home.record_lists import (
    capture_spec,
    party_spec,
    party_work,
    place_spec,
    place_work,
)
from src.application.use_cases.home.review import Entry, review_spec, undo_cell
from src.application.use_cases.home.table import (
    Add,
    Ask,
    Column,
    Group,
    ListParams,
    ListRead,
    ListSpec,
    Row,
    run_list,
)
from src.application.use_cases.home.undo import AgentWrite, Moved
from src.domain.entities.home import (
    Blocker,
    Item,
    ItemDate,
    ItemPlace,
    Party,
    Phase,
    Place,
)
from src.domain.exceptions import ValidationError
from src.domain.home_order import ProjectGroup, StepGroup
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_agent_change,
    make_item,
    make_project,
)
from tests.fixtures.mocks import make_home_uow

NOW = datetime(2026, 12, 17, 9, tzinfo=UTC)
MADE = datetime(2026, 12, 1, tzinfo=UTC)
MOVE_IN = Phase(
    id=uuid4(),
    name="Move-in",
    position=0,
    starts_on=date(2026, 12, 7),
    ends_on=date(2027, 1, 19),
)
LATER = Phase(id=uuid4(), name="Later", position=1)
SUMMIT = Party(id=uuid4(), name="Summit Roofing", kind="firm", trade="Roofing")
KITCHEN = Place(id=uuid4(), name="Kitchen")
SINK = Place(id=uuid4(), name="Sink", part_of_id=KITCHEN.id)
ROOF = make_item(
    type="project",
    title="Roof",
    parent_id=None,
    phase_id=MOVE_IN.id,
    priority="must",
    owner_person_id=ALICE.id,
    created_at=MADE,
)
LATE = make_item(
    title="Book a start date",
    parent_id=ROOF.id,
    doer_party_id=SUMMIT.id,
    created_at=MADE,
)
WAITING = make_item(
    title="Fix the drip",
    parent_id=ROOF.id,
    waiting_on_party_id=SUMMIT.id,
    asked_on=date(2026, 12, 15),
    created_at=MADE,
)
COLOUR = make_item(
    type="decision",
    title="Colour",
    parent_id=ROOF.id,
    pick="one",
    owner_person_id=ALICE.id,
    created_at=MADE,
)
CHOSEN = make_item(
    type="decision",
    title="Contractor",
    parent_id=ROOF.id,
    pick="any",
    status="decided",
    decided_by=str(ALICE.id),
    owner_person_id=ALICE.id,
    created_at=MADE,
)
ITEMS = (ROOF, LATE, WAITING, COLOUR, CHOSEN)


def _uow(
    items: Sequence[Item] = ITEMS,
    blockers: Sequence[Blocker] = (),
    phases: Sequence[Phase] = (MOVE_IN, LATER),
    parties: Sequence[Party] = (SUMMIT,),
) -> AsyncMock:
    return make_home_uow(
        [ALICE, BOB],
        NOW,
        items=items,
        dates=[
            ItemDate(
                id=uuid4(),
                item_id=LATE.id,
                kind="finish",
                value=date(2026, 12, 15),
                source="mail",
                confirmed_on=None,
            )
        ],
        blockers=blockers,
        phases=list(phases),
        parties=list(parties),
        places=[KITCHEN, SINK],
        item_places=[ItemPlace(id=uuid4(), item_id=WAITING.id, place_id=SINK.id)],
    )


async def _sheet(
    items: Sequence[Item] = ITEMS,
    blockers: Sequence[Blocker] = (),
    phases: Sequence[Phase] = (MOVE_IN, LATER),
) -> Sheet:
    return Sheet(await read_home(_uow(items, blockers, phases), NOW), ALICE.id)


async def _specs(s: Sheet) -> dict[str, tuple[ListSpec[Any], Sequence[Any]]]:
    """Every list's spec with its records."""
    items = list(s.read.items.values())
    tasks = [i for i in items if i.type == "task"]
    decisions = [i for i in items if i.type == "decision"]
    projects = [i for i in items if i.type == "project"]
    return {
        "tasks": (task_spec(s, tasks), tasks),
        "projects": (project_spec(s), projects),
        "decisions": (decision_spec(s, decisions), decisions),
        "parties": (party_spec(s), party_work(s)),
        "places": (place_spec(s), place_work(s)),
        "captures": (capture_spec(s), []),
        "review": (review_spec(read_words(s.read), s.read.items, {}, {}, "Alice"), []),
    }


def _read(spec: ListSpec[Any], records: Sequence[Any], **params: str) -> ListRead:
    return run_list(spec, records, ListParams(**params))


def _top(read: ListRead) -> list[Group]:
    """The groups that are in no other."""
    return [g for g in read.groups if g.parent_key is None]


def _labels(columns: Sequence[Column]) -> dict[str, str]:
    return {c.key: c.label for c in columns}


async def test_every_list_title_min_width_is_240_and_no_column_is_a_link() -> None:
    s = await _sheet()
    columns: list[Column] = []
    for spec, _records in (await _specs(s)).values():
        columns += [c for v in spec.views for c in v.columns]
    columns += (await needs_you(_uow(), ALICE.id)).columns
    assert {c.min_width for c in columns if c.key == "title"} == {240}
    assert "link" not in {c.kind for c in columns}


def test_health_unknown_and_late_date_has_tone_only() -> None:
    assert HEALTH["not_known"][0] == "Unknown"
    late = day_cell(date(2026, 12, 9), NOW.date(), late=True)
    assert (late.text, late.tone, late.detail) == ("Dec 9", "destructive", None)
    booked = day_cell(date(2026, 12, 20), NOW.date(), detail="booked")
    assert booked.detail == "booked"


def _adds(
    specs: Mapping[str, tuple[ListSpec[Any], Sequence[Any]]], kind: str, group: str
) -> dict[str, Add | None]:
    """What each group of a list adds, by the group's label."""
    read = _read(*specs[kind], group=group)
    return {g.label: next(iter(g.adds), None) for g in read.groups}


async def test_a_group_says_what_it_adds() -> None:
    specs = await _specs(await _sheet())

    def labels(kind: str, group: str) -> set[str | None]:
        return {a and a.label for a in _adds(specs, kind, group).values()}

    assert labels("tasks", "project") == {"Add task"}
    assert labels("tasks", "who") == {"Add task for Summit Roofing", None}, (
        "Nobody yet takes no Add"
    )
    assert labels("tasks", "none") == {"Add task"}
    assert labels("projects", "priority") == {"Add project"}
    assert labels("projects", "phase") == {"Add project", None}, "none in a priority"
    assert labels("projects", "who") == {"Add project"}
    assert labels("decisions", "project") == {"Add decision"}
    assert labels("decisions", "who") == {
        "Add decision for Alice",
        "Add decision for either of us",
    }
    kinds = specs["parties"][0].group_bys[0].groups(set())
    assert [(a.label, a.type, a.defaults) for g in kinds for a in g.adds] == [
        ("Add person", "party", {"kind": "person"}),
        ("Add firm", "party", {"kind": "firm"}),
        ("Add agency", "party", {"kind": "agency"}),
        ("Add group", "party", {"kind": "group"}),
        ("Add agent", "party", {"kind": "agent"}),
        ("Add other", "party", {"kind": "other"}),
    ]
    assert labels("places", "part_of") == labels("places", "none") == {"Add place"}
    inside = _adds(specs, "places", "part_of")["Kitchen"]
    assert inside is not None
    assert inside.defaults == {"part_of_id": str(KITCHEN.id)}


async def test_a_new_projects_owner_is_the_reader() -> None:
    specs = await _specs(await _sheet())
    reader, bob = str(ALICE.id), str(BOB.id)
    in_phase = _adds(specs, "projects", "phase")["Move-in"]
    assert in_phase is not None
    assert in_phase.defaults == {
        "owner_person_id": reader,
        "phase_id": str(MOVE_IN.id),
    }
    assert in_phase.ask is None

    def by_who(kind: str) -> list[Mapping[str, str | None]]:
        [by] = [g for g in specs[kind][0].group_bys if g.key == "who"]
        return [a.defaults for g in by.groups(set()) for a in g.adds]

    assert by_who("projects") == [{"owner_person_id": reader}, {"owner_person_id": bob}]
    mine = {"owner_person_id": reader, "pick": "one"}
    assert by_who("decisions") == [
        {**mine, "decided_by": rule} for rule in (reader, bob, "both", None)
    ]


async def test_an_ungrouped_list_asks_for_the_project() -> None:
    specs = await _specs(await _sheet())
    project = Ask(field="parent_id", label="Project", pickers_key="projects")
    for kind, group in (
        ("tasks", "none"),
        ("decisions", "none"),
        ("tasks", "who"),
        ("decisions", "who"),
    ):
        found = [a for a in _adds(specs, kind, group).values() if a]
        assert found
        assert {a.ask for a in found} == {project}, (kind, group)
    for kind in ("tasks", "decisions"):
        assert {a and a.ask for a in _adds(specs, kind, "project").values()} == {None}
        empty = _read(*specs[kind]).empty
        assert [a.ask for a in empty.adds] == [project]
    s = await _sheet()
    steps = _steps(s)
    under = [LATE]
    assert {
        a.ask
        for group in ("none", "who")
        for g in _read(steps, under, group=group).groups
        for a in g.adds
    } == {None}, "a project's own list adds to the project"


async def test_an_ungrouped_party_list_asks_for_the_kind() -> None:
    specs = await _specs(await _sheet())
    [add] = _adds(specs, "parties", "none").values()
    assert add is not None
    assert (add.label, add.defaults) == ("Add person or firm", {})
    assert add.ask is not None
    assert (add.ask.field, add.ask.label) == ("kind", "Kind")
    assert [c.value for c in add.ask.choices] == [
        "person",
        "firm",
        "agency",
        "group",
        "agent",
        "other",
    ]


async def test_a_phases_projects_group_under_it_alone() -> None:
    s = await _sheet()
    read = _read(project_spec(s, MOVE_IN.id), [ROOF])
    assert [g.label for g in _top(read)] == ["Move-in"]
    for group in ("phase", "priority", "who", "none"):
        adds = [
            a
            for g in _read(project_spec(s, MOVE_IN.id), [ROOF], group=group).groups
            for a in g.adds
        ]
        assert adds
        assert {a.defaults["phase_id"] for a in adds} == {str(MOVE_IN.id)}, group


async def test_a_closed_project_takes_no_work() -> None:
    for status in ("done", "dropped", "merged"):
        into = ROOF.id if status == "merged" else None
        shed = make_project("Shed", status=status, merged_into_id=into)
        hung = make_item(title="Hang the gate", parent_id=shed.id, status="open")
        s = await _sheet((*ITEMS, shed, hung))
        assert step_adds(s, shed) == ()
        groups = {
            g.label: bool(g.adds)
            for g in _read(task_spec(s, [LATE, hung]), [LATE, hung]).groups
        }
        assert groups == {"Roof": True, "Shed": False}


async def test_work_a_new_task_would_not_join_adds_nothing() -> None:
    """A merged party, a closed project, a decision, and a place: a task added to their
    work would be refused, open under a closed project, or not shown."""
    old = Party(id=uuid4(), name="Summit", kind="firm", merged_into_id=SUMMIT.id)
    shed = make_project("Shed", status="done")
    # Its doer gives the Who grouping a group that would add.
    swept = make_item(
        title="Sweep it", parent_id=shed.id, status="done", doer_party_id=SUMMIT.id
    )
    uow = _uow((*ITEMS, shed, swept), parties=(SUMMIT, old))

    async def adds(scope: Scope) -> bool:
        reads = [
            await home_list(uow, ALICE.id, "tasks", ListParams(group=group), scope)
            for group in ("project", "who", "none")
        ]
        return any(r.empty.adds or any(g.adds for g in r.groups) for r in reads)

    assert await adds(Scope(party=SUMMIT.id))
    assert await adds(Scope(project=ROOF.id))
    assert not await adds(Scope(party=old.id))
    assert not await adds(Scope(project=shed.id))
    assert not await adds(Scope(decision=COLOUR.id))
    assert not await adds(Scope(place=SINK.id))


async def test_a_narrowed_list_with_no_rows_adds_nothing() -> None:
    specs = await _specs(await _sheet())
    assert _read(*specs["tasks"], q="zzz").empty.adds == ()


async def test_phase_groups_meta_is_dates_and_no_phase_only_with_rows() -> None:
    spec, records = (await _specs(await _sheet()))["projects"]
    read = _read(spec, records)
    assert [(g.label, g.meta, g.count) for g in _top(read)] == [
        ("Move-in", f"Dec 7 {DASH} Jan 19", 1),
        ("Later", None, 0),
    ]
    loose = make_item(
        type="project",
        title="Shed",
        parent_id=None,
        owner_person_id=BOB.id,
        created_at=MADE,
    )
    spec, records = (await _specs(await _sheet((*ITEMS, loose))))["projects"]
    assert [g.label for g in _top(_read(spec, records))] == [
        "Move-in",
        "Later",
        "No phase",
    ]


SOMEDAY = Phase(id=uuid4(), name="Someday", position=2)


def _in_later(title: str, status: str, **fields: Any) -> Item:
    return make_item(
        type="project",
        title=title,
        parent_id=None,
        phase_id=LATER.id,
        status=status,
        owner_person_id=BOB.id,
        created_at=MADE,
        **fields,
    )


async def test_a_finished_phase_shows_only_with_rows() -> None:
    """Later's projects are all done or dropped: it leaves Open and Mine, and shows on
    Done with its project. Someday has no project, so it shows for one to be added."""
    shed = _in_later("Shed", "done")
    path = _in_later("Path", "dropped")
    gate = make_item(title="Hang the gate", parent_id=shed.id, status="done")
    s = await _sheet((*ITEMS, shed, path, gate), phases=(MOVE_IN, LATER, SOMEDAY))
    specs = await _specs(s)

    def groups(kind: str, **params: str) -> list[tuple[str, int, str | None]]:
        spec, records = specs[kind]
        read = _read(spec, records, **params)
        return [
            (g.label, g.count, next(iter(g.adds)).label if g.adds else None)
            for g in _top(read)
        ]

    shown = [("Move-in", 1, "Add project"), ("Someday", 0, "Add project")]
    assert groups("projects") == shown
    assert groups("projects", view="mine") == shown
    assert groups("projects", view="done", group="phase") == [
        ("Move-in", 0, None),
        ("Later", 1, None),
        ("Someday", 0, None),
    ]
    assert [g[0] for g in groups("tasks", group="phase")] == ["Move-in", "Someday"]
    assert [g[:2] for g in groups("tasks", view="done", group="phase")] == [
        ("Move-in", 0),
        ("Later", 1),
        ("Someday", 0),
    ]


async def test_a_phase_with_a_project_still_to_do_shows_without_rows() -> None:
    """Later holds a done project and one on hold, Bob's: Alice's Mine view has no row
    in it, and it still shows."""
    held = _in_later("Pond", "on_hold")
    s = await _sheet((*ITEMS, _in_later("Shed", "done"), held))
    spec, records = (await _specs(s))["projects"]
    mine = _top(_read(spec, records, view="mine"))
    assert [(g.label, g.count) for g in mine] == [
        ("Move-in", 1),
        ("Later", 0),
    ]


async def test_tasks_columns_sorts_and_labels() -> None:
    spec, records = (await _specs(await _sheet()))["tasks"]
    read = _read(spec, records)
    assert _labels(read.columns) == {
        "check": "",
        "title": "Task",
        "status": "Status",
        "who": "Who",
        "due": "Due",
        "waits": "Waits on",
        "place": "Place",
        "project": "Project",
        "phase": "Phase",
        "owner": "Owner",
        "firm_due": "Firm due",
        "changed": "Changed",
    }
    assert [(x.key, x.label) for x in spec.sorts] == [
        ("order", "Order"),
        ("title", "Task"),
        ("due", "Due"),
        ("asked", "Asked"),
        ("status", "Status"),
        ("who", "Who"),
        ("changed", "Changed"),
        ("closed", "Closed"),
    ]
    assert _labels(_read(spec, records, view="done").columns)["closed"] == "Closed"
    assert {g.key: g.label for g in read.controls.group_bys}["who"] == "Who"
    assert {f.key: f.label for f in read.controls.filters}["who"] == "Who"
    [group] = read.groups
    assert group.meta == "Move-in · Must · 1 late"
    by_who = _read(spec, records, group="who")
    assert {c.key for c in by_who.columns if c.grouped} == {"who"}
    sorted_ = _read(spec, records, sort="who")
    assert sorted_.sorted_words == "Sorted by Who"


async def test_decisions_views_sorts_meta_and_words() -> None:
    spec, records = (await _specs(await _sheet()))["decisions"]
    read = _read(spec, records)
    assert [v.key for v in read.controls.views] == ["to_decide", "decided", "all"]
    assert [x.key for x in spec.sorts] == [
        "order",
        "title",
        "due",
        "waiting_work",
        "decided",
    ]
    labels = _labels(read.columns)
    assert (labels["who"], labels["due"]) == ("Who", "Due")
    [group] = read.groups
    assert (group.label, group.meta) == ("Roof", "Move-in")
    assert {c.key for c in read.columns if c.grouped} == {"project", "phase"}
    assert read.rows[0].cells["pick"].text == "One"
    assert "decided" not in read.rows[0].cells
    final = make_item(
        type="decision",
        title="Gutters",
        parent_id=ROOF.id,
        pick="one",
        status="final",
        decided_by=str(ALICE.id),
        owner_person_id=ALICE.id,
        created_at=MADE,
    )
    spec, records = (await _specs(await _sheet((*ITEMS, final))))["decisions"]
    [row] = _read(spec, records, view="decided").rows
    assert row.cells["decided"].text == "Alice"


async def test_parties_list_headers_sorts_and_views() -> None:
    spec, records = (await _specs(await _sheet()))["parties"]
    read = _read(spec, records)
    labels = _labels(read.columns)
    assert (labels["waits"], labels["reach_by"]) == ("Waiting", "Reach by")
    assert [x.key for x in spec.sorts] == ["title", "open_work", "asked"]
    assert {v.key: v.label for v in read.controls.views}["working"] == "With work"


async def test_places_list_words_sorts_and_place_tone() -> None:
    spec, records = (await _specs(await _sheet()))["places"]
    read = _read(spec, records)
    assert _labels(read.columns)["firms"] == "Firms"
    assert [x.key for x in spec.sorts] == ["title", "open_work"]
    assert {v.key: v.label for v in read.controls.views}["with_work"] == "With work"
    assert [g.meta for g in read.groups] == [None, None]
    avatar = read.rows[0].cells["title"].avatar
    assert avatar is not None
    assert avatar.tone == "place"


async def test_captures_sorts_and_whose_groups() -> None:
    spec, _records = (await _specs(await _sheet()))["captures"]
    assert [x.key for x in spec.sorts] == ["newest", "handled"]
    whose = spec.group_bys[0].groups(set())
    assert [(g.label, g.meta, g.folded) for g in whose] == [
        ("Alice", None, False),
        ("Bob", None, True),
    ]


async def test_undo_cell_words() -> None:
    s = await _sheet()
    words = read_words(s.read)
    change = make_agent_change(record_id=CHOSEN.id, field="title")

    def cell(write: AgentWrite, *, mine: bool) -> tuple[str | None, int]:
        found = undo_cell(
            words,
            Entry((change,), mine, "Title"),
            ReviewedWrite(write=write, words="Title", author="planner", moved=()),
            s.read.items,
        )
        return found.text, len(found.actions)

    plain = AgentWrite((change,), made=False, moved=())
    moved = AgentWrite((change,), made=False, moved=(Moved("title", "Paint", "Stain"),))
    added = AgentWrite((change,), made=True, moved=(), undoable=False)
    assert cell(plain, mine=True) == (None, 1)
    assert cell(moved, mine=True) == (None, 0)
    assert cell(plain, mine=False) == ("Alice's", 0)
    found = undo_cell(
        words,
        Entry((change,), True, "Title"),
        ReviewedWrite(write=added, words="Title", author="planner", moved=()),
        s.read.items,
    )
    assert (found.text, found.actions) == (None, ()), "the Change cell says Added"


async def test_empty_words_are_one_line_with_the_readers_name() -> None:
    specs = await _specs(await _sheet())
    empty = {
        kind: {v.key: v.empty.title for v in spec.views}
        for kind, (spec, _records) in specs.items()
    }
    assert empty["tasks"]["mine"] == "Nothing for Alice"
    assert empty["projects"] == {
        "open": "No open projects",
        "mine": "Alice owns no open project",
        "done": "No done projects",
    }
    assert empty["review"] == {
        "mine": "No agent changes on Alice's items",
        "all": "No agent changes",
    }
    assert not any("." in t for e in empty.values() for t in e.values())


def _steps(s: Sheet) -> ListSpec[Item]:
    under = [i for i in s.read.items.values() if i.parent_id == ROOF.id]
    return task_spec(s, under, steps_of=ROOF, within={"parent_id": str(ROOF.id)})


def _row(read: ListRead, title: str) -> Row:
    return next(r for r in read.rows if r.cells["title"].text == title)


async def test_a_decision_awaiting_confirmation_is_open_work() -> None:
    s = await _sheet()
    under = [i for i in ITEMS if i.parent_id == ROOF.id]
    steps = run_list(_steps(s), under, ListParams())
    waiting = _row(steps, "Contractor")
    assert (waiting.group_key, waiting.done) == (str(ROOF.id), False)
    spec, records = (await _specs(s))["decisions"]
    assert "Contractor" in {r.cells["title"].text for r in _read(spec, records).rows}
    assert _read(spec, records, view="decided").rows == ()
    record = item_record(s, CHOSEN, "decisions", 0)
    assert record.done is False
    assert [a.key for a in record.actions if a.primary] == ["confirm"]


async def test_a_project_scope_offers_only_steps_and_hides_work_behind_a_choice() -> (
    None
):
    white = make_item(
        type="option", title="White", parent_id=COLOUR.id, created_at=MADE
    )
    paint = make_item(title="Paint it white", parent_id=white.id, created_at=MADE)
    s = await _sheet((*ITEMS, white, paint))
    scoped = [LATE, WAITING, COLOUR, CHOSEN, paint]
    read = run_list(_steps(s), scoped, ListParams())
    assert [v.key for v in read.controls.views] == ["steps"]
    assert "Paint it white" not in {r.cells["title"].text for r in read.rows}
    with pytest.raises(ValidationError):
        run_list(_steps(s), scoped, ListParams(view="open"))
    tasks, _records = (await _specs(s))["tasks"]
    assert next(v.key for v in tasks.views) == "open"


async def test_a_projects_open_steps_group_is_open_not_the_projects_title() -> None:
    read = run_list(_steps(await _sheet()), [LATE, WAITING], ListParams())
    assert [g.label for g in read.groups] == ["Open"]


async def test_a_records_list_is_whole_unless_see_all_returns_the_rest() -> None:
    loose = [make_item(title=f"Loose {n}", doer_party_id=SUMMIT.id) for n in range(12)]
    s = await _sheet((*ITEMS, *loose))
    record = party_record(s, SUMMIT, 0)
    none = next(x for x in record.lists if x.title == "No project")
    assert (len(none.entries), none.more) == (12, None)
    steps = [
        make_item(title=f"Step {n}", parent_id=ROOF.id, position=n) for n in range(8)
    ]
    s = await _sheet((*ITEMS, *steps))
    [listed] = [
        x for x in item_record(s, ROOF, "projects", 0).lists if x.key == "steps"
    ]
    assert len(listed.entries) == 7
    assert listed.more is not None
    assert (listed.more.list, dict(listed.more.query)) == (
        "tasks",
        {"project": str(ROOF.id)},
    )


async def test_a_done_projects_primary_action_is_reopen() -> None:
    done = make_item(
        type="project",
        title="Porch",
        parent_id=None,
        status="done",
        owner_person_id=ALICE.id,
        created_at=MADE,
    )
    s = await _sheet((*ITEMS, done))
    assert [
        a.key for a in item_record(s, done, "projects", 0).actions if a.primary
    ] == ["reopen"]
    assert [
        a.key for a in item_record(s, ROOF, "projects", 0).actions if a.primary
    ] == [], "its steps are added in their list"


async def test_a_done_tasks_mark_reopens_it_and_its_record_sends_no_reopen() -> None:
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    dropped = make_item(title="Ask twice", parent_id=ROOF.id, status="dropped")
    s = await _sheet((*ITEMS, done, dropped))
    assert task_row(s, done, "done").toggle is not None
    assert task_row(s, dropped, "done").toggle is None
    assert task_row(s, LATE, "done").toggle is not None
    record = item_record(s, done, "tasks", 0)
    assert record.toggle is not None
    assert "reopen" not in {a.key for a in record.actions}


async def test_who_status_due_and_waits_columns_have_one_width_on_every_list() -> None:
    s = await _sheet()
    specs = await _specs(s)
    columns = [c for spec, _r in specs.values() for v in spec.views for c in v.columns]
    widths = {(c.key, c.width) for c in columns if c.kind == "who"}
    assert {w for _k, w in widths} == {176}
    assert {c.width for c in columns if c.key == "status"} == {104}
    assert {c.width for c in columns if c.key == "due"} == {128}
    needs = {c.key: c.width for c in (await needs_you(_uow(), ALICE.id)).columns}
    # Narrower Who and When keep Project shown at 1440.
    assert (needs["status"], needs["who"], needs["when"], needs["why"]) == (
        104,
        150,
        92,
        240,
    )
    tasks = _labels_widths(specs["tasks"][0].views[0].columns)
    assert (tasks["status"], tasks["who"], tasks["due"], tasks["waits"]) == (
        104,
        176,
        128,
        240,
    )


def _labels_widths(columns: Sequence[Column]) -> dict[str, int | None]:
    return {c.key: c.width for c in columns}


async def test_a_task_done_by_and_waiting_on_one_firm_says_only_when_it_was_asked() -> (
    None
):
    own = make_item(
        title="Chase the quote",
        parent_id=ROOF.id,
        doer_party_id=SUMMIT.id,
        waiting_on_party_id=SUMMIT.id,
        asked_on=date(2026, 12, 15),
        created_at=MADE,
    )
    s = await _sheet((*ITEMS, own))
    spec, records = (await _specs(s))["tasks"]
    read = _read(spec, records)
    mine = _row(read, "Chase the quote").cells["waits"]
    assert (mine.text, mine.detail, mine.avatar) == ("Asked Dec 15", None, None)
    other = _row(read, "Fix the drip").cells["waits"]
    assert (other.text, other.detail) == ("Summit Roofing", "asked Dec 15")


async def test_a_task_records_overdue_reply_shows_its_lateness_once() -> None:
    own = make_item(
        title="Chase the quote",
        parent_id=ROOF.id,
        doer_party_id=SUMMIT.id,
        waiting_on_party_id=SUMMIT.id,
        asked_on=date(2026, 12, 1),
        expect_by=date(2026, 12, 10),
        created_at=MADE,
    )
    s = await _sheet((*ITEMS, own))
    record = item_record(s, own, "tasks", 0)
    assert "waiting_overdue" in s.read.views[own.id].flags
    fields = {f.key: f.cell for f in record.fields}
    assert (fields["expect_by"].text, fields["expect_by"].tone) == ("Dec 10", None)
    assert fields["waits"].text == "Summit Roofing"
    assert fields["asked_on"].text == "Dec 1"


async def test_waits_on_takes_no_tone_for_a_late_reply() -> None:
    overdue = make_item(
        title="Quote the gutters",
        parent_id=ROOF.id,
        waiting_on_party_id=SUMMIT.id,
        asked_on=date(2026, 11, 20),
        created_at=MADE,
    )
    s = await _sheet((*ITEMS, overdue))
    spec, records = (await _specs(s))["tasks"]
    row = _row(_read(spec, records), "Quote the gutters")
    assert row.flags, "the overdue reply keeps its flag"
    assert row.cells["waits"].tone is None


async def test_a_project_row_names_the_party_its_task_waits_on() -> None:
    shed = make_item(
        type="project",
        title="Shed",
        parent_id=None,
        owner_person_id=ALICE.id,
        created_at=MADE,
    )
    quote = make_item(
        title="Quote the shed",
        parent_id=shed.id,
        doer_party_id=SUMMIT.id,
        waiting_on_party_id=SUMMIT.id,
        asked_on=date(2026, 12, 15),
        created_at=MADE,
    )
    s = await _sheet((*ITEMS, shed, quote))
    spec, records = (await _specs(s))["projects"]
    waits = _row(_read(spec, records), "Shed").cells["waits"]
    assert (waits.text, waits.detail) == ("Summit Roofing", "asked Dec 15")


def _blocker(item: Item, blocker: Item) -> Blocker:
    return Blocker(
        id=uuid4(),
        item_id=item.id,
        blocker_id=blocker.id,
        added_change_id=None,
        ended_change_id=None,
    )


async def test_a_projects_next_step_is_its_first_task_to_do_never_a_blocked_one() -> (
    None
):
    """Late leads; a blocked or waiting task is never next; the rest follow by date."""
    blocked = make_item(title="Lay the felt", parent_id=ROOF.id, created_at=MADE)
    ready = make_item(title="Order shingles", parent_id=ROOF.id, created_at=MADE)
    blockers = [_blocker(blocked, WAITING)]

    async def next_step(items: Sequence[Item]) -> str | None:
        spec, records = (await _specs(await _sheet(items, blockers)))["projects"]
        return _row(_read(spec, records), "Roof").cells["next"].text

    assert await next_step((*ITEMS, blocked, ready)) == LATE.title
    done = attrs.evolve(LATE, status="done")
    assert await next_step((ROOF, done, WAITING, blocked, ready)) == ready.title


async def test_owner_is_not_grouped_where_a_group_holds_two_owners() -> None:
    gutters = make_item(
        type="decision",
        title="Gutters",
        parent_id=ROOF.id,
        pick="one",
        status="final",
        owner_person_id=BOB.id,
        created_at=MADE,
    )
    copper = make_item(
        type="option", title="Copper", parent_id=gutters.id, status="decided"
    )
    hang = make_item(title="Hang the gutters", parent_id=copper.id, created_at=MADE)
    s = await _sheet((*ITEMS, gutters, copper, hang))
    tasks = [i for i in s.read.items.values() if i.type == "task"]
    for spec, view in (
        (task_spec(s, tasks), "open"),
        (task_spec(s, tasks, steps_of=ROOF), "steps"),
    ):
        read = _read(spec, tasks, view=view)
        roof = {r.cells["owner"].text for r in read.rows if r.group_key == str(ROOF.id)}
        assert roof == {"Alice", "Bob"}
        grouped = {c.key for c in read.columns if c.grouped}
        assert {"project", "phase"} <= grouped
        assert "owner" not in grouped


async def test_blocker_choices_are_open_items_that_close_no_loop() -> None:
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    s = await _sheet((*ITEMS, done), [_blocker(WAITING, LATE)])
    late = {c.label for c in item_record(s, LATE, "tasks", 0).blocker_choices}
    assert "Book a start date" not in late, "never itself"
    assert "Roof" not in late, "the project above it would loop"
    assert "Fix the drip" not in late, "it waits on this one: a loop"
    assert "Get quotes" not in late, "done work is no choice"
    assert {"Colour", "Contractor"} <= late
    waiting = item_record(s, WAITING, "tasks", 0).blocker_choices
    assert "Book a start date" not in {c.label for c in waiting}, "blocks it already"
    [colour] = [c for c in waiting if c.label == "Colour"]
    assert (colour.value, colour.kind, colour.detail) == (
        str(COLOUR.id),
        "decision",
        "Roof",
    )


async def test_status_actions_carry_the_status_they_set_and_expect() -> None:
    proposed = make_item(title="Insulate", parent_id=ROOF.id, status="proposed")
    porch = make_item(
        type="project",
        title="Porch",
        parent_id=None,
        status="done",
        owner_person_id=ALICE.id,
    )
    s = await _sheet((*ITEMS, proposed, porch))

    def writes(item: Item) -> dict[str, tuple[str | None, str | None]]:
        return {
            a.key: (a.defaults.get("status"), a.expect_status)
            for a in item_record(s, item, "tasks", 0).actions
            if a.expect_status
        }

    assert writes(proposed) == {
        "yes": ("open", "proposed"),
        "no": ("dropped", "proposed"),
    }
    assert writes(porch) == {"reopen": ("open", "done")}


async def test_the_mark_writes_done_from_open_and_open_from_done() -> None:
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    s = await _sheet((*ITEMS, done))
    for item, to, expect in ((LATE, "done", "open"), (done, "open", "done")):
        row = task_row(s, item, "g")
        record = item_record(s, item, "tasks", 0)
        for toggle in (row.toggle, record.toggle):
            assert toggle is not None
            assert (toggle.defaults["status"], toggle.expect_status) == (to, expect)
    assert task_row(s, COLOUR, "g").toggle is None


@pytest.mark.parametrize(("under", "accepts"), [("open", False), ("done", True)])
async def test_the_mark_offers_done_only_where_the_write_accepts_it(
    under: str, accepts: bool
) -> None:
    task = make_item(title="Order the shingles", parent_id=ROOF.id, created_at=MADE)
    step = make_item(title="Count the bundles", parent_id=task.id, status=under)
    items = (*ITEMS, task, step)
    uow = _uow(items)
    uow.items.get_by_id.side_effect = {i.id: i for i in items}.get
    uow.items.save.side_effect = lambda i: i
    s = Sheet(await read_home(uow, NOW), ALICE.id)
    row, record = task_row(s, task, "g"), item_record(s, task, "tasks", 0)
    assert (row.toggle is not None, record.toggle is not None) == (accepts, accepts)
    for status in (row.cells["status"], record.status):
        assert status.picker is not None
        assert ("done" in {c.value for c in status.picker.choices}) is accepts
    roof = item_record(s, ROOF, "projects", 0).status.picker
    assert roof is not None
    assert "done" not in {c.value for c in roof.choices}, "open work is under it"
    ctx = WriteContext(actor=Actor.person(ALICE.id), why="Done")
    write = apply_item_changes(
        uow, ChangeRecorder.start(ctx), task, {"status": "done"}, {}
    )
    if accepts:
        assert (await write).status == "done"
    else:
        with pytest.raises(ValidationError, match="still open"):
            await write


@pytest.mark.parametrize(("parent", "accepts"), [("open", True), ("merged", False)])
async def test_a_done_task_offers_reopening_only_where_the_write_accepts_it(
    parent: str, accepts: bool
) -> None:
    over = make_item(
        title="Order the shingles",
        parent_id=ROOF.id,
        status=parent,
        merged_into_id=LATE.id if parent == "merged" else None,
    )
    task = make_item(title="Count the bundles", parent_id=over.id, status="done")
    items = (*ITEMS, over, task)
    uow = _uow(items)
    uow.items.get_by_id.side_effect = {i.id: i for i in items}.get
    uow.items.save.side_effect = lambda i: i
    s = Sheet(await read_home(uow, NOW), ALICE.id)
    row, record = task_row(s, task, "g"), item_record(s, task, "tasks", 0)
    assert (row.toggle is not None, record.toggle is not None) == (accepts, accepts)
    for status in (row.cells["status"], record.status):
        choices = {c.value for c in status.picker.choices} if status.picker else set()
        assert ("open" in choices) is accepts
    ctx = WriteContext(actor=Actor.person(ALICE.id), why="Reopen")
    write = apply_item_changes(
        uow, ChangeRecorder.start(ctx), task, {"status": "open"}, {}
    )
    if accepts:
        assert (await write).status == "open"
    else:
        with pytest.raises(ValidationError, match="merged"):
            await write


async def test_a_record_sends_no_history_action_since_history_shows_as_its_own_part() -> (
    None
):
    s = await _sheet()
    party = next(iter(s.read.parties.values()))
    for record in (
        item_record(s, ROOF, "projects", 0),
        item_record(s, LATE, "tasks", 0),
        party_record(s, party, 0),
    ):
        assert "history" not in {a.key for a in record.actions}


async def test_a_done_task_with_open_work_under_it_still_offers_reopening() -> None:
    task = make_item(title="Order the shingles", parent_id=ROOF.id, status="done")
    step = make_item(title="Count the bundles", parent_id=task.id)
    s = await _sheet((*ITEMS, task, step))
    toggle = task_row(s, task, "g").toggle
    assert toggle is not None
    assert (toggle.key, toggle.defaults["status"]) == ("reopen", "open")


async def test_an_options_answers_are_its_actions() -> None:
    asked = make_item(
        type="option", title="Grey", parent_id=COLOUR.id, status="proposed"
    )
    white = make_item(type="option", title="White", parent_id=COLOUR.id)
    s = await _sheet((*ITEMS, asked, white))
    options = {o.title: o for o in item_record(s, COLOUR, "decisions", 0).options}
    assert [
        (a.key, a.defaults["status"], a.expect_status) for a in options["Grey"].actions
    ] == [("yes", "open", "proposed"), ("no", "dropped", "proposed")]
    assert options["White"].actions == ()


async def test_a_decisions_pick_is_sent_only_while_its_pick_is_open() -> None:
    s = await _sheet()
    pick = item_record(s, COLOUR, "decisions", 0).pick
    assert pick is not None
    assert (pick.value, pick.label) == ("one", "One")
    assert item_record(s, CHOSEN, "decisions", 0).pick is None


async def test_the_tree_sends_its_nodes_only() -> None:
    white = make_item(
        type="option", title="White", parent_id=COLOUR.id, status="decided"
    )
    paint = make_item(title="Paint it white", parent_id=white.id)
    s = await _sheet((*ITEMS, white, paint))
    tree = item_record(s, COLOUR, "decisions", 0).tree
    assert tree is not None
    assert [f.name for f in attrs.fields(type(tree))] == ["nodes"]
    assert [f.name for f in attrs.fields(type(tree.nodes[0]))] == [
        "id",
        "title",
        "type",
        "parent_id",
        "status",
        "done",
    ]
    nodes = {n.title: n.done for n in tree.nodes}
    assert nodes == {"Colour": False, "White": True, "Paint it white": False}


async def test_an_open_tasks_mark_is_named_mark_done_and_a_done_tasks_reopen() -> None:
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    s = await _sheet((*ITEMS, done))
    labels = {
        i.title: t.label for i in (LATE, done) if (t := task_row(s, i, "g").toggle)
    }
    assert labels == {"Book a start date": "Mark done", "Get quotes": "Reopen"}


async def test_an_option_says_its_status_only_once_it_is_settled() -> None:
    white = make_item(type="option", title="White", parent_id=COLOUR.id)
    grey = make_item(
        type="option", title="Grey", parent_id=COLOUR.id, status="proposed"
    )
    oak = make_item(type="option", title="Oak", parent_id=CHOSEN.id, status="decided")
    ash = make_item(type="option", title="Ash", parent_id=CHOSEN.id, status="dropped")
    s = await _sheet((*ITEMS, white, grey, oak, ash))
    words = {
        o.title: o.status.text
        for d in (COLOUR, CHOSEN)
        for o in item_record(s, d, "decisions", 0).options
    }
    assert words["White"] is None, "the pick control says it is open"
    assert words["Grey"] is None, "its Yes and No say it waits on an answer"
    assert (words["Oak"], words["Ash"]) == ("Chosen", "Not chosen")


async def test_a_decision_with_options_leaves_the_answer_to_them() -> None:
    floor = attrs.evolve(CHOSEN, outcome="Oak")
    oak = make_item(type="option", title="Oak", parent_id=floor.id, status="decided")
    without = await _sheet((ROOF, floor))
    told = {f.key: f for f in item_record(without, floor, "decisions", 0).fields}
    assert told["answer"].cell.text == "Oak"
    s = await _sheet((ROOF, floor, oak))
    assert "answer" not in {f.key for f in item_record(s, floor, "decisions", 0).fields}


async def test_a_record_that_lists_its_places_has_no_places_field() -> None:
    attic = Place(id=uuid4(), name="Attic")
    s = await _sheet()
    task = item_record(s, WAITING, "tasks", 0)
    assert "places" in {f.key for f in task.fields}, "one place is a field"
    assert "places" not in {x.key for x in task.lists}
    roof = item_record(s, ROOF, "projects", 0)
    assert "places" in {x.key for x in roof.lists}
    assert "places" not in {f.key for f in roof.fields}
    uow = _uow()
    uow.places.list_all.return_value = [KITCHEN, SINK, attic]
    uow.item_places.list_active.return_value = [
        ItemPlace(id=uuid4(), item_id=WAITING.id, place_id=p.id) for p in (SINK, attic)
    ]
    two = item_record(Sheet(await read_home(uow, NOW), ALICE.id), WAITING, "tasks", 0)
    assert "places" in {x.key for x in two.lists}
    assert "places" not in {f.key for f in two.fields}


async def test_the_pickers_items_are_the_open_items_but_options_in_home_order() -> None:
    white = make_item(type="option", title="White", parent_id=COLOUR.id)
    items = (*ITEMS, white)
    s = await _sheet(items)
    picked = (await home_pickers(_uow(items), ALICE.id)).items
    in_order = sorted(
        (ROOF, LATE, WAITING, COLOUR, CHOSEN), key=lambda i: s.order.get(i.id, 0)
    )
    assert [(c.label, c.kind) for c in picked] == [(i.title, i.type) for i in in_order]
    assert {c.label: c.detail for c in picked}["Colour"] == "Roof"


async def test_every_record_field_names_its_kind() -> None:
    target = make_item(
        type="project",
        title="Porch",
        parent_id=None,
        owner_person_id=ALICE.id,
        target=date(2027, 2, 1),
    )
    s = await _sheet((*ITEMS, target))
    records = [
        item_record(s, LATE, "tasks", 0),
        item_record(s, WAITING, "tasks", 0),
        item_record(s, COLOUR, "decisions", 0),
        item_record(s, target, "projects", 0),
        party_record(s, SUMMIT, 0),
    ]
    kinds = {f.key: f.kind for r in records for f in r.fields}
    assert all(kinds.values())
    assert kinds["health"] == "status"
    assert kinds["asked_on"] == kinds["target"] == kinds["finish"] == "date"
    assert kinds["who"] == "who"
    assert kinds["places"] == kinds["kind"] == "text"


async def test_waits_on_carries_no_tone() -> None:
    overdue = make_item(
        title="Quote the gutters",
        parent_id=ROOF.id,
        waiting_on_party_id=SUMMIT.id,
        asked_on=date(2026, 11, 20),
    )
    s = await _sheet((*ITEMS, overdue))
    specs = await _specs(s)
    for kind, title in (
        ("tasks", "Quote the gutters"),
        ("projects", "Roof"),
        ("parties", "Summit Roofing"),
    ):
        spec, records = specs[kind]
        waits = _row(_read(spec, records), title).cells["waits"]
        assert waits.text, kind
        assert waits.tone is None, kind


async def test_waits_on_names_the_step_alone_when_the_status_says_after_a_step() -> (
    None
):
    patch = make_item(title="Patch the holes", parent_id=ROOF.id)
    paint = make_item(title="Paint the trim", parent_id=ROOF.id)
    held = make_item(title="Sand the deck", parent_id=ROOF.id, status="on_hold")
    s = await _sheet(
        (*ITEMS, patch, paint, held), [_blocker(paint, patch), _blocker(held, patch)]
    )
    spec, records = (await _specs(s))["tasks"]
    read = _read(spec, records)
    behind = _row(read, "Paint the trim")
    assert behind.cells["status"].text == "Blocked"
    assert behind.cells["waits"].text == "Patch the holes"
    on_hold = _row(read, "Sand the deck")
    assert on_hold.cells["status"].text == "On hold"
    assert on_hold.cells["waits"].text == "After: Patch the holes"


async def test_by_date_drops_project_before_who() -> None:
    spec, _records = (await _specs(await _sheet()))["tasks"]
    ranks = {c.key: c.drop_rank for c in spec.view("by_date").columns}
    assert (ranks["project"], ranks["who"]) == (4, 5)


async def test_projects_drop_place_and_priority_before_waits_on() -> None:
    spec, _records = (await _specs(await _sheet()))["projects"]
    ranks = {c.key: c.drop_rank for c in spec.views[0].columns}
    assert (ranks["place"], ranks["priority"], ranks["waits"]) == (1, 2, 4)


async def test_owner_is_the_last_tasks_column_a_wide_pane_shows() -> None:
    spec, _records = (await _specs(await _sheet()))["tasks"]
    for view in spec.views:
        hidden = [c.key for c in view.columns if c.hidden]
        assert hidden[-3:] == ["firm_due", "changed", "owner"], view.key


# -- Order and drag ------------------------------------------------------------------


async def test_projects_nest_priorities_under_phases() -> None:
    could = make_project("Gutters", phase_id=MOVE_IN.id, priority="could")
    loose = make_project("Shed")
    spec, records = (await _specs(await _sheet((*ITEMS, could, loose))))["projects"]
    read = _read(spec, records)
    assert [r.cells["title"].text for r in read.rows] == ["Roof", "Gutters", "Shed"]
    assert [r.group_key for r in read.rows] == [
        f"{MOVE_IN.id}/must",
        f"{MOVE_IN.id}/could",
        "none/none",
    ]
    nested = [g for g in read.groups if g.parent_key == str(MOVE_IN.id)]
    assert [(g.label, g.count, g.reorder_group) for g in nested] == [
        ("Must", 1, ProjectGroup(MOVE_IN.id, "must")),
        ("Should", 0, ProjectGroup(MOVE_IN.id, "should")),
        ("Could", 1, ProjectGroup(MOVE_IN.id, "could")),
        ("Won't", 0, ProjectGroup(MOVE_IN.id, "wont")),
        ("No priority", 0, ProjectGroup(MOVE_IN.id, None)),
    ]
    assert {c.key for c in read.columns if c.grouped} == {"phase", "priority"}
    assert read.columns[0].width == 60


async def test_a_phase_header_counts_its_projects() -> None:
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    items = (
        *ITEMS,
        done,
        make_project("Gutters", phase_id=MOVE_IN.id),
        make_project("Shed"),
    )
    spec, records = (await _specs(await _sheet(items)))["projects"]
    move_in, later, none = _top(_read(spec, records))
    assert [g.count for g in (move_in, later, none)] == [2, 0, 1]
    assert move_in.progress is not None
    assert move_in.progress.words == "1/3"
    assert (later.progress, move_in.reorder_group) == (None, None)
    searched = _top(_read(spec, records, q="gutters"))
    assert [(g.label, g.count) for g in searched] == [("Move-in", 1)]


async def test_rows_drag_only_in_order_under_the_order_grouping() -> None:
    specs = await _specs(await _sheet())

    def drags(kind: str, **params: str) -> tuple[bool, set[bool]]:
        read = _read(*specs[kind], **params)
        return read.reorders, {r.can_drag for r in read.rows}

    for kind in ("projects", "tasks", "decisions"):
        assert drags(kind) == (True, {True}), kind
        assert drags(kind, sort="due") == (True, {False}), kind
        assert drags(kind, group="none") == (True, {False}), kind
    assert drags("projects", group="priority") == (True, {False})
    assert drags("tasks", view="soon") == (False, {False})
    assert drags("decisions", view="all") == (False, {False})


async def test_a_nested_or_settled_step_cannot_drag() -> None:
    nested = make_item(title="Count the nails", parent_id=LATE.id, created_at=MADE)
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    items = (*ITEMS, nested, done)
    s = await _sheet(items)
    under = [i for i in items if i.type != "project"]
    read = run_list(task_spec(s, under, steps_of=ROOF), under, ListParams())
    assert read.reorders
    group = StepGroup(ROOF.id)
    assert {
        r.cells["title"].text: (r.can_drag, r.reorder_group) for r in read.rows
    } == {
        "Book a start date": (True, group),
        "Count the nails": (False, None),
        "Fix the drip": (True, group),
        "Colour": (True, group),
        "Contractor": (True, group),
        "Get quotes": (False, None),
    }
    assert [(g.label, g.reorder_group) for g in read.groups] == [
        ("Open", group),
        ("Done", None),
    ]


async def test_a_project_row_names_the_group_a_dropped_step_joins() -> None:
    shed = make_project("Shed")
    swept = make_item(title="Sweep it", parent_id=shed.id, status="done")
    spec, records = (await _specs(await _sheet((*ITEMS, shed, swept))))["projects"]
    read = _read(spec, records)
    roof, empty = _row(read, "Roof"), _row(read, "Shed")
    assert roof.child_reorder_group == StepGroup(ROOF.id)
    assert empty.child_reorder_group == StepGroup(shed.id)
    assert (roof.has_children, empty.has_children) == (True, False)


async def test_grouped_another_way_says_grouped_by() -> None:
    specs = await _specs(await _sheet())
    projects, tasks = specs["projects"], specs["tasks"]
    assert _read(*projects).sorted_words is None
    assert _read(*projects, group="priority").sorted_words == "Grouped by Priority"
    assert _read(*projects, group="none").sorted_words == "Not grouped"
    both = _read(*projects, group="priority", sort="due")
    assert both.sorted_words == "Sorted by Due"
    assert _read(*tasks, view="soon", group="who").sorted_words is None


async def test_a_sorted_people_list_does_not_reorder() -> None:
    read = _read(*(await _specs(await _sheet()))["parties"], sort="open_work")
    assert (read.reorders, read.sorted_words) == (False, "Sorted by Open work")
    assert not any(r.can_drag for r in read.rows)


async def test_pickers_list_each_placement() -> None:
    uow = _uow((*ITEMS, make_project("Shed"), make_project("Porch", status="done")))
    placements = (await home_pickers(uow, ALICE.id)).placements
    assert [p.label for p in placements if p.kind == "project"] == [
        f"{phase} · {priority}"
        for phase in ("Move-in", "Later", "No phase")
        for priority in ("Must", "Should", "Could", "Won't", "No priority")
    ]
    assert placements[0].group == ProjectGroup(MOVE_IN.id, "must")
    roof, shed = [p for p in placements if p.kind == "step"]
    assert (roof.label, roof.detail, roof.group) == (
        "Roof",
        "Move-in",
        StepGroup(ROOF.id),
    )
    assert (shed.label, shed.detail) == ("Shed", "No phase")
    assert len({p.value for p in placements}) == len(placements)


# -- Cells edited where they are read ------------------------------------------------


async def _task(**fields: Any) -> tuple[Sheet, Item]:
    """A sheet whose Roof has one more task, with these fields."""
    task = make_item(
        title="Order shingles", parent_id=ROOF.id, created_at=MADE, **fields
    )
    return await _sheet((*ITEMS, task)), task


async def test_a_row_title_is_not_edited() -> None:
    s = await _sheet()
    for kind in ("tasks", "projects", "decisions", "parties", "places"):
        spec, records = (await _specs(s))[kind]
        rows = _read(spec, records).rows
        assert rows
        assert all(r.cells["title"].picker is None for r in rows), kind


async def test_each_editable_cell_names_its_write() -> None:
    s = await _sheet()
    specs = await _specs(s)

    def writes(kind: str, title: str) -> dict[str, tuple[str, str, str | None]]:
        spec, records = specs[kind]
        row = _row(_read(spec, records), title)
        return {
            key: (p.kind, p.write.route, p.write.field or p.write.date_kind)
            for key, c in row.cells.items()
            if (p := c.picker) is not None
        }

    assert writes("tasks", "Book a start date") == {
        "status": ("choice", "item", "status"),
        "who": ("search", "item", "doer_party_id"),
        "due": ("date", "item_date", "finish"),
        "project": ("search", "parent", None),
        "firm_due": ("date", "item", "firm_due"),
    }
    assert writes("projects", "Roof") == {
        "status": ("choice", "item", "status"),
        "who": ("choice", "item", "owner_person_id"),
        "due": ("date", "item", "target"),
        "phase": ("choice", "item", "phase_id"),
        "priority": ("choice", "item", "priority"),
    }
    assert writes("parties", "Summit Roofing") == {
        "kind": ("choice", "party", "kind"),
        "trade": ("text", "party", "trade"),
        "reach_by": ("search", "party", "reach_by_id"),
        "member_of": ("search", "party", "member_of_id"),
        "referred_by": ("search", "party", "referred_by_id"),
        "license": ("text", "party", "license"),
    }
    assert writes("places", "Sink") == {
        "part_of": ("search", "place", "part_of_id"),
        "other_names": ("text", "place", "other_names"),
    }
    assert writes("decisions", "Colour") == {
        "status": ("choice", "item", "status"),
        "who": ("choice", "item", "decided_by"),
        "due": ("date", "item", "target"),
        "project": ("search", "parent", None),
        "pick": ("choice", "item", "pick"),
    }


async def test_a_firm_due_is_edited_as_itself() -> None:
    s, task = await _task(
        firm_due=date(2026, 12, 20), firm_due_set_by_party_id=SUMMIT.id
    )
    due = task_row(s, task, "g").cells["due"]
    assert (due.text, due.title) == ("Dec 20", "Set by Summit Roofing")
    assert due.picker is not None
    assert due.picker.write.field == "firm_due"
    assert due.picker.write.also_clear == {"firm_due_set_by_party_id": None}
    assert due.picker.next is None, "it names who set it already"


async def test_a_decisions_due_edits_its_target() -> None:
    paint = make_item(
        type="decision",
        title="Paint",
        parent_id=ROOF.id,
        pick="one",
        owner_person_id=ALICE.id,
        target=date(2027, 1, 9),
        firm_due=date(2027, 1, 4),
        firm_due_set_by_party_id=SUMMIT.id,
        created_at=MADE,
        fallback_option_id=uuid4(),
    )
    s = await _sheet((*ITEMS, paint))
    spec, records = (await _specs(s))["decisions"]
    due = _row(_read(spec, records), "Paint").cells["due"]
    assert due.text == "Jan 4", "the first day that needs the choice"
    assert due.value == "2027-01-09"
    assert due.picker is not None
    assert due.picker.write.field == "target"


async def test_a_moved_date_asks_why_and_a_first_date_does_not() -> None:
    s, task = await _task()
    for item, asks in ((LATE, True), (task, False)):
        due = task_row(s, item, "g").cells["due"].picker
        assert due is not None
        assert (due.why_required, due.source_required) == (asks, True)
        assert due.source == ("mail" if asks else None)
    for target, asks in ((date(2027, 2, 1), True), (None, False)):
        porch = attrs.evolve(ROOF, target=target)
        fields = {f.key: f for f in item_record(s, porch, "projects", 0).fields}
        picker = fields["target"].cell.picker
        assert picker is not None
        assert (picker.why_required, picker.source_required) == (asks, False)


async def test_an_open_project_offers_no_empty_owner() -> None:
    proposed = attrs.evolve(ROOF, id=uuid4(), status="proposed", owner_person_id=None)
    s = await _sheet((*ITEMS, proposed))
    spec, records = (await _specs(s))["projects"]
    choices = {
        r.id: [c.label for c in p.choices]
        for r in _read(spec, records).rows
        if (p := r.cells["who"].picker)
    }
    assert choices[ROOF.id] == ["Alice", "Bob"]
    item = {f.key: f for f in item_record(s, proposed, "projects", 0).fields}
    picker = item["owner"].cell.picker
    assert picker is not None
    assert [c.label for c in picker.choices] == ["Alice", "Bob", "No one"]


async def test_a_nested_or_settled_step_keeps_its_project() -> None:
    under = make_item(title="Count the bundles", parent_id=LATE.id, created_at=MADE)
    done = make_item(title="Get quotes", parent_id=ROOF.id, status="done")
    s = await _sheet((*ITEMS, under, done))
    movable = {
        i.title: task_row(s, i, "g").cells["project"].picker is not None
        for i in (LATE, under, done)
    }
    assert movable == {
        "Book a start date": True,
        "Count the bundles": False,
        "Get quotes": False,
    }


async def test_not_recorded_is_never_offered() -> None:
    old = attrs.evolve(CHOSEN, id=uuid4(), status="final", decided_by="not_recorded")
    s = await _sheet((*ITEMS, old))
    who = {f.key: f for f in item_record(s, old, "decisions", 0).fields}["who"].cell
    assert (who.text, who.value) == ("Either of us", "not_recorded")
    assert who.picker is not None
    assert [(c.value, c.label) for c in who.picker.choices] == [
        (str(ALICE.id), "Alice"),
        (str(BOB.id), "Bob"),
        ("both", "Both of us"),
        (None, "Either of us"),
    ]


async def test_only_a_records_own_status_is_edited_there() -> None:
    white = make_item(type="option", title="White", parent_id=CHOSEN.id)
    s = await _sheet((*ITEMS, white))
    roof = item_record(s, ROOF, "projects", 0)
    assert roof.status is not None
    assert roof.status.picker is not None
    steps = next(x for x in roof.lists if x.key == "steps").entries
    assert all(e.status and e.status.picker is None for e in steps)


async def test_the_status_there_is_now_reads_as_the_cell_does() -> None:
    s = await _sheet()
    status = task_row(s, LATE, "g").cells["status"]
    assert status.picker is not None
    words = {c.value: c.label for c in status.picker.choices}
    assert (status.text, words["open"]) == ("Late", "Late")
    assert words["on_hold"] == "On hold"


async def test_an_owner_from_above_can_be_made_the_decisions_own() -> None:
    proposed = attrs.evolve(COLOUR, id=uuid4(), status="proposed", owner_person_id=None)
    s = await _sheet((*ITEMS, proposed))
    owners = {
        i.id: {f.key: f for f in item_record(s, i, "decisions", 0).fields}["owner"].cell
        for i in (COLOUR, proposed)
    }
    assert owners[COLOUR.id].value == str(ALICE.id)
    inherited = owners[proposed.id]
    assert (inherited.text, inherited.value) == ("Alice", None)
    assert inherited.picker is not None
    assert {c.value for c in inherited.picker.choices} >= {str(ALICE.id), None}
