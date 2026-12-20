"""One item's record: the fields it sends, which are edited, and its actions."""

from datetime import UTC, date, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import attrs

from src.application.use_cases.home.cells import Sheet
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.home.record import (
    Field,
    Record,
    item_record,
    party_record,
    place_record,
)
from src.application.use_cases.home.table import Add, Ask, Cell, Choice, Picker
from src.domain.entities.home import Item, ItemStatus, ItemType, Party, Place
from tests.fixtures.factories import ALICE, BOB, make_item, make_project
from tests.fixtures.mocks import make_home_uow

NOW = datetime(2026, 12, 17, 9, tzinfo=UTC)
SUMMIT = Party(id=uuid4(), name="Summit Roofing", kind="firm")
ROOF = make_project(title="Roof")
KITCHEN = Place(id=uuid4(), name="Kitchen", other_names=("Galley", "Cook room"))
SINK = Place(id=uuid4(), name="Sink", part_of_id=KITCHEN.id)
PLACES = [KITCHEN, SINK]


async def _sheet(*items: Item, parties: tuple[Party, ...] = (SUMMIT,)) -> Sheet:
    uow = make_home_uow(
        [ALICE, BOB], NOW, items=[ROOF, *items], parties=list(parties), places=PLACES
    )
    return Sheet(await read_home(uow, NOW), ALICE.id)


async def _record(*items: Item) -> Record:
    """The record of the first item, with the others in the home."""
    return item_record(await _sheet(*items), items[0], "tasks", 0)


def _fields(record: Record) -> dict[str, Field]:
    return {f.key: f for f in record.fields}


def _picker(cell: Cell) -> Picker:
    assert cell.picker is not None
    return cell.picker


def _task(**fields: Any) -> Item:
    return make_item(title="Order shingles", parent_id=ROOF.id, **fields)


WAIT = {"waiting_on_party_id": SUMMIT.id, "asked_on": date(2026, 12, 10)}
FIRM = {"firm_due": date(2027, 1, 4), "firm_due_set_by_party_id": SUMMIT.id}
FULL = {
    **WAIT,
    **FIRM,
    "expect_by": date(2026, 12, 20),
    "lead_time_days": 3,
    "target": date(2027, 1, 2),
    "notes": "Two bundles short",
}


async def test_a_record_sends_each_field_once_set_or_not() -> None:
    own: dict[ItemType, dict[str, object]] = {
        "task": {"doer_party_id": SUMMIT.id},
        "project": {"parent_id": None, "owner_person_id": ALICE.id},
        "decision": {"pick": "one", "owner_person_id": ALICE.id},
    }
    for kind, fields in own.items():
        bare = make_item(**{"type": kind, "parent_id": ROOF.id, **fields})
        firm = {"fallback_option_id": uuid4()} if kind == "decision" else {}
        full = attrs.evolve(bare, **cast(dict[str, Any], FULL | firm))
        keys = [f.key for f in (await _record(bare)).fields]
        assert len(set(keys)) == len(keys), kind
        assert [f.key for f in (await _record(full)).fields] == keys, kind
        writes = [
            (p.write.field, p.write.date_kind)
            for f in (await _record(full)).fields
            if (p := f.cell.picker)
        ]
        assert len(set(writes)) == len(writes), "no field has two editors"


async def test_an_empty_rare_field_waits_in_the_details() -> None:
    bare = _fields(await _record(_task()))
    full = _fields(await _record(_task(**FULL)))
    assert [k for k, f in bare.items() if not f.more] == [
        "who",
        "owner",
        "finish",
        "project",
        "waits",
    ] + (["changed"] if bare["changed"].cell.text else [])
    for key in ("firm_due", "set_by", "asked_on", "expect_by", "lead_time"):
        assert (bare[key].more, full[key].more) == (True, False), key
    assert bare["finish"].label == "Due"
    assert full["lead_time"].cell.text == "3"


async def test_open_work_always_shows_its_wait_and_every_item_its_notes() -> None:
    decision = make_item(
        type="decision", parent_id=ROOF.id, pick="one", owner_person_id=ALICE.id
    )
    for item, more in (
        (_task(), False),
        (decision, False),
        (_task(status="done"), True),
        (make_project(title="Porch"), True),
    ):
        record = await _record(item)
        assert _fields(record)["waits"].more is more, item.title
        assert record.notes is not None
        assert (record.notes.label, record.notes.cell.text) == ("Notes", None)
        assert _picker(record.notes.cell).write.field == "notes"
    noted = (await _record(_task(**FULL))).notes
    assert noted is not None
    assert noted.cell.value == "Two bundles short"


async def test_can_start_is_left_out_while_empty() -> None:
    assert "can_start" not in _fields(await _record(_task()))


async def test_a_decisions_pick_and_fallback_stay_in_the_details() -> None:
    decision = make_item(
        type="decision", parent_id=ROOF.id, pick="one", owner_person_id=ALICE.id
    )
    white = make_item(type="option", title="White", parent_id=decision.id)
    chosen = attrs.evolve(decision, fallback_option_id=white.id)
    fields = _fields(await _record(chosen, white))
    assert (fields["pick"].more, fields["fallback"].more) == (True, True)
    assert fields["fallback"].cell.text == "White"
    assert [c.label for c in _picker(fields["fallback"].cell).choices] == [
        "White",
        "None",
    ]
    firm = _fields(await _record(attrs.evolve(chosen, **FIRM), white))
    assert [c.label for c in _picker(firm["fallback"].cell).choices] == ["White"]
    assert _fields(await _record(decision))["fallback"].cell.picker is None


async def test_only_the_days_that_have_passed_are_marked_so() -> None:
    for kind in ("task", "decision", "project"):
        item = make_item(**{
            "type": kind,
            "parent_id": None if kind == "project" else ROOF.id,
            "owner_person_id": None if kind == "task" else ALICE.id,
            "pick": "one" if kind == "decision" else None,
            **WAIT,
        })
        fields = _fields(await _record(item))
        past = {k for k, f in fields.items() if f.cell.picker and f.cell.picker.past}
        assert past == {"asked_on", "started"}, kind


async def test_a_first_wait_is_asked_today() -> None:
    first = _picker(_fields(await _record(_task()))["waits"].cell)
    assert first.write.also == {"asked_on": "2026-12-17"}
    moved = _picker(_fields(await _record(_task(**WAIT)))["waits"].cell)
    assert moved.write.also == {}, "the day it was asked stands"


async def test_clearing_a_wait_clears_its_days() -> None:
    fields = _fields(await _record(_task(**WAIT)))
    waits = _picker(fields["waits"].cell)
    assert [(c.value, c.label) for c in waits.choices] == [(None, "No one")]
    assert waits.write.also_clear == {"asked_on": None, "expect_by": None}
    assert _picker(fields["asked_on"].cell).nullable is False
    assert _picker(fields["expect_by"].cell).nullable is True


async def test_a_waits_days_and_a_firm_dues_setter_are_set_with_it() -> None:
    bare = _fields(await _record(_task()))
    assert {
        key: bare[key].cell.picker for key in ("asked_on", "expect_by", "set_by")
    } == {"asked_on": None, "expect_by": None, "set_by": None}
    setter = _picker(_fields(await _record(_task(**FIRM)))["set_by"].cell)
    assert setter.choices == (), "a firm due names who set it"


async def test_a_first_firm_due_asks_who_set_it() -> None:
    first = _picker(_fields(await _record(_task()))["firm_due"].cell)
    assert first.next is not None
    assert first.next.label == "Set by"
    assert first.next.picker.write.field == "firm_due_set_by_party_id"
    moved = _picker(_fields(await _record(_task(**FIRM)))["firm_due"].cell)
    assert moved.next is None
    assert moved.write.also_clear == {"firm_due_set_by_party_id": None}


async def test_chased_clears_an_expected_day_that_passed() -> None:
    async def chased(**fields: Any) -> dict[str, str | None]:
        record = await _record(_task(**WAIT, **fields))
        return dict(next(a for a in record.actions if a.key == "chased").defaults)

    today = {"asked_on": "2026-12-17"}
    assert await chased() == today
    assert await chased(expect_by=date(2026, 12, 20)) == today
    assert await chased(expect_by=date(2026, 12, 14)) == today | {"expect_by": None}


async def test_no_action_edits_a_field() -> None:
    decision = make_item(
        type="decision", parent_id=ROOF.id, pick="one", owner_person_id=ALICE.id
    )
    project = make_project(title="Porch")
    for item in (_task(), decision, project):
        record = await _record(item)
        assert {a.key for a in record.actions} <= {"choose", "links"}
        assert record.title_picker is not None
        assert record.title_picker.nullable is False
        assert record.notes is not None
        assert _picker(record.notes.cell).nullable is True


async def test_an_option_has_only_its_answers() -> None:
    decision = make_item(
        type="decision", parent_id=ROOF.id, pick="one", owner_person_id=ALICE.id
    )
    option = make_item(type="option", parent_id=decision.id)
    assert (await _record(option, decision)).actions == ()


# -- People, firms, and places -------------------------------------------------------


async def test_each_party_and_place_field_names_its_write() -> None:
    firm = Party(
        id=uuid4(), name="Alice Oak", kind="person", other_names=("Oak, Inc.", "OF")
    )
    s = await _sheet(parties=(SUMMIT, firm))
    party, place = party_record(s, firm, 0), place_record(s, KITCHEN, 0)

    def writes(record: Record) -> dict[str, tuple[str, str, str | None]]:
        pickers = {f.key: _picker(f.cell) for f in record.fields}
        assert record.title_picker is not None
        pickers["title"] = record.title_picker
        return {k: (p.kind, p.write.route, p.write.field) for k, p in pickers.items()}

    assert writes(party) == {
        "title": ("text", "party", "name"),
        "kind": ("choice", "party", "kind"),
        "trade": ("text", "party", "trade"),
        "other_names": ("text", "party", "other_names"),
        "member_of": ("search", "party", "member_of_id"),
        "reach_by": ("search", "party", "reach_by_id"),
        "referred_by": ("search", "party", "referred_by_id"),
        "license": ("text", "party", "license"),
        "person": ("choice", "party", "person_id"),
    }
    assert writes(place) == {
        "title": ("text", "place", "name"),
        "part_of": ("search", "place", "part_of_id"),
        "other_names": ("text", "place", "other_names"),
        "area": ("text", "place", "area_key"),
    }
    assert not any(f.more for f in (*party.fields, *place.fields))
    names = _fields(party)["other_names"].cell
    assert (names.text, names.value) == ("Oak, Inc.; OF", "Oak, Inc.; OF")
    assert _picker(names).separator == ";"
    assert party.title_picker is not None
    assert party.title_picker.nullable is False


async def test_a_merged_party_is_not_edited() -> None:
    old = Party(
        id=uuid4(), name="Summit", kind="firm", trade="Roofs", merged_into_id=SUMMIT.id
    )
    record = party_record(await _sheet(parties=(SUMMIT, old)), old, 0)
    assert [f.key for f in record.fields] == ["merged_into", "kind", "trade"]
    assert all(f.cell.picker is None for f in record.fields)
    assert (record.title_picker, record.actions, record.lists) == (None, (), ())


async def test_a_partys_work_ends_with_an_add_that_asks_for_the_project() -> None:
    task = _task(doer_party_id=SUMMIT.id)
    member = Party(id=uuid4(), name="Ann", kind="person", member_of_id=SUMMIT.id)
    s = await _sheet(ROOF, task, parties=(SUMMIT, member))
    record = party_record(s, SUMMIT, 0)
    assert record.actions == ()
    assert [(x.key, x.title) for x in record.lists] == [
        (str(ROOF.id), "Roof"),
        ("work", None),
        ("members", "Members"),
    ]
    assert record.lists[1].adds == (
        Add(
            label="Add task for Summit Roofing",
            type="task",
            defaults={"doer_party_id": str(SUMMIT.id)},
            ask=Ask(field="parent_id", label="Project", pickers_key="projects"),
        ),
    )


async def test_a_record_is_not_offered_itself_or_what_is_inside_it() -> None:
    crew = Party(id=uuid4(), name="Crew", kind="group", member_of_id=SUMMIT.id)
    ann = Party(id=uuid4(), name="Ann", kind="person", member_of_id=crew.id)
    s = await _sheet(parties=(SUMMIT, crew, ann))

    def omits(record: Record) -> dict[str, set[UUID]]:
        pickers = {f.key: f.cell.picker for f in record.fields}
        return {k: set(p.omits) for k, p in pickers.items() if p and p.pickers_key}

    assert omits(party_record(s, SUMMIT, 0)) == {
        "member_of": {SUMMIT.id, crew.id, ann.id},
        "reach_by": {SUMMIT.id},
        "referred_by": {SUMMIT.id},
    }
    assert omits(party_record(s, ann, 0))["member_of"] == {ann.id}
    assert omits(place_record(s, KITCHEN, 0)) == {"part_of": {KITCHEN.id, SINK.id}}


async def test_a_new_record_is_asked_for_by_its_label() -> None:
    s = await _sheet()
    [inside] = place_record(s, KITCHEN, 0).lists[0].adds
    steps = item_record(s, ROOF, "projects", 0).lists[0].adds
    assert inside.name_label == "Name"
    assert {a.name_label for a in steps} == {"Title"}


async def test_a_closed_projects_record_adds_nothing() -> None:
    done = attrs.evolve(ROOF, status="done")
    lists = item_record(await _sheet(done), done, "projects", 0).lists
    assert not any(x.adds for x in lists)


async def test_a_project_adds_tasks_and_decisions() -> None:
    record = item_record(await _sheet(), ROOF, "projects", 0)
    [steps] = [x for x in record.lists if x.key == "steps"]
    here = {"parent_id": str(ROOF.id)}
    mine = {"owner_person_id": str(ALICE.id), "pick": "one"}
    assert steps.adds == (
        Add(label="Add task", type="task", defaults=here),
        Add(label="Add decision", type="decision", defaults={**mine, **here}),
    )


async def test_only_an_open_decision_adds_options() -> None:
    async def adds(status: ItemStatus) -> list[str]:
        decision = make_item(
            type="decision",
            parent_id=ROOF.id,
            pick="one",
            status=status,
            owner_person_id=ALICE.id,
        )
        return [a.label for a in (await _record(decision)).option_adds]

    assert await adds("open") == await adds("proposed") == ["Add option"]
    assert await adds("decided") == await adds("final") == await adds("dropped") == []
    assert (await _record(_task())).option_adds == ()


async def test_a_place_with_nothing_inside_still_adds() -> None:
    s = await _sheet()
    for place in (SINK, KITCHEN):
        inside = place_record(s, place, 0).lists[0]
        assert (inside.key, inside.adds) == (
            "inside",
            (
                Add(
                    label="Add place",
                    type="place",
                    defaults={"part_of_id": str(place.id)},
                    name_label="Name",
                ),
            ),
        )


async def test_is_one_of_us_offers_each_person_and_no() -> None:
    ann = Party(id=uuid4(), name="Ann", kind="person")
    ours = attrs.evolve(SUMMIT, person_id=ALICE.id)
    s = await _sheet(parties=(ann, ours))
    assert "person" not in _fields(party_record(s, SUMMIT, 0)), "a firm is not one"
    assert "person" in _fields(party_record(s, ours, 0)), "but it can be cleared"
    assert _picker(_fields(party_record(s, ann, 0))["person"].cell).choices == (
        Choice(str(ALICE.id), ALICE.name),
        Choice(str(BOB.id), BOB.name),
        Choice(None, "No"),
    )
