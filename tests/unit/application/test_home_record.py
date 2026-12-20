"""One item's record: the fields it sends, which are edited, and its actions."""

from datetime import UTC, date, datetime
from typing import Any, cast
from uuid import uuid4

import attrs

from src.application.use_cases.home.cells import Sheet
from src.application.use_cases.home.reads import read_home
from src.application.use_cases.home.record import Field, Record, item_record
from src.application.use_cases.home.table import Cell, Picker
from src.domain.entities.home import Item, ItemType, Party
from tests.fixtures.factories import ALICE, BOB, make_item, make_project
from tests.fixtures.mocks import make_home_uow

NOW = datetime(2026, 12, 17, 9, tzinfo=UTC)
SUMMIT = Party(id=uuid4(), name="Summit Roofing", kind="firm")
ROOF = make_project(title="Roof")


async def _record(*items: Item) -> Record:
    """The record of the first item, with the others in the home."""
    uow = make_home_uow([ALICE, BOB], NOW, items=[ROOF, *items], parties=[SUMMIT])
    return item_record(Sheet(await read_home(uow, NOW), ALICE.id), items[0], "tasks", 0)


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
        assert not {"change", "dates"} & {a.key for a in record.actions}
        assert record.form is None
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
