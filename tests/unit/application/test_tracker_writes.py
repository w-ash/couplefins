"""The shared steps that build a new link or item place and record its change, for one
write or a batch."""

from uuid import uuid4

from src.application.use_cases._shared.tracker_writes import (
    ChangeRecorder,
    new_item_place,
    new_link,
)
from src.domain.entities.work import Place
from tests.fixtures.factories import make_person_context, make_work_item


def test_new_link_records_its_blocker_and_names_that_change() -> None:
    rec = ChangeRecorder.start(make_person_context())
    item_id, blocker = uuid4(), make_work_item(ref=7)

    link = new_link(rec, item_id, blocker)

    [change] = rec.changes
    assert (change.record_table, change.record_id, change.field) == (
        "work_links",
        item_id,
        "blocked_by",
    )
    assert (change.old_value, change.new_value) == (None, "W-7")
    assert (link.item_id, link.blocker_id) == (item_id, blocker.id)
    assert link.added_change_id == change.id
    assert link.ended_change_id is None


def test_new_item_place_records_the_place_by_name() -> None:
    rec = ChangeRecorder.start(make_person_context())
    item_id = uuid4()
    place = Place(id=uuid4(), name="Garden")

    placed = new_item_place(rec, item_id, place)

    [change] = rec.changes
    assert (change.record_table, change.field, change.new_value) == (
        "work_item_places",
        "place",
        "Garden",
    )
    assert (placed.item_id, placed.place_id) == (item_id, place.id)
    assert placed.ended_change_id is None
