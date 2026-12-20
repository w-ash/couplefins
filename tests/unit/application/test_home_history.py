"""A record's history in words: one entry per write, and nothing said twice."""

from datetime import UTC, datetime
from uuid import uuid4

from attrs import evolve
import pytest

from src.application.use_cases.home.history import (
    LogWords,
    given_reason,
    review_words,
    word_history,
)
from src.application.use_cases.home.undo import AgentWrite, Moved
from src.domain.entities.home import Change
from tests.fixtures.factories import ALICE, BOB

NOW = datetime(2026, 12, 14, 12, tzinfo=UTC)
TASK, OAK, SHED = uuid4(), uuid4(), uuid4()
WORDS = LogWords(
    {
        str(ALICE.id): "Alice",
        str(BOB.id): "Bob",
        str(OAK): "Oak Fence Co",
        str(SHED): "Build the shed",
        "W-2": "Buy posts",
    },
    NOW,
)
BASE = Change(
    id=uuid4(),
    at=NOW,
    actor_kind="person",
    person_id=ALICE.id,
    for_person_id=None,
    token_name=None,
    role=None,
    channel="web",
    record_kind="item",
    record_id=TASK,
    field="status",
    value_read=None,
    old_value=None,
    new_value=None,
    why="Rain all week",
    source=None,
    state="applied",
)


def _change(
    field: str, old: str | None, new: str | None, day: int = 14, **kw: object
) -> Change:
    at = datetime(2026, 12, day, 12, tzinfo=UTC)
    return evolve(
        BASE, id=uuid4(), at=at, field=field, old_value=old, new_value=new, **kw
    )


def _agent(
    field: str, old: str | None, new: str | None, day: int = 14, **kw: object
) -> Change:
    said = {
        "actor_kind": "agent",
        "person_id": None,
        "for_person_id": ALICE.id,
        "token_name": "writer",
        "agent_label": "helper",
        "source": "an email",
    }
    return _change(field, old, new, day, **(said | kw))


def _said(*changes: Change) -> list[tuple[str, ...]]:
    return [(e.headline, *e.details) for e in word_history(WORDS, changes).entries]


def test_a_new_item_reads_added_with_no_list_of_its_fields() -> None:
    made = [
        _change("ref", None, "W-4"),
        _change("title", None, "Pour the pad"),
        _change("status", None, "open"),
        _change("parent_id", None, str(SHED)),
        _change("notes", None, ""),
    ]
    assert _said(*made) == [("Added",)]
    made[2] = _change("status", None, "proposed")
    assert _said(*made) == [("Proposed",)]


def test_a_new_party_reads_added() -> None:
    made = [
        _change("name", None, "Oak Fence Co", record_kind="party"),
        _change("kind", None, "firm", record_kind="party"),
    ]
    assert _said(*made) == [("Added",)]


@pytest.mark.parametrize(
    ("field", "old", "new", "said"),
    [
        ("status", "open", "dropped", "Dropped"),
        ("status", "open", "done", "Marked done"),
        ("status", "done", "open", "Reopened"),
        ("status", "on_hold", "open", "Taken off hold"),
        ("status", "proposed", "open", "Agreed to"),
        ("status", "open", "final", "Decided"),
        ("status", "decided", "final", "Made final"),
        ("title", "Pour it", "Pour the pad", "Renamed from “Pour it” to “Pour the pad”"),
        ("parent_id", None, str(SHED), "Moved under Build the shed"),
        ("waiting_on_party_id", str(OAK), None, "No longer waits on Oak Fence Co"),
        ("waiting_on_party_id", str(OAK), str(BOB.id),
         "Now waits on Bob (was Oak Fence Co)"),
        ("merged_into_id", None, str(SHED), "Merged into Build the shed"),
        # The import kept the old record's own text.
        ("target", None, "mid-December", "Target set to mid-December"),
        # Free text stays as written, though it reads like a day or a ref.
        ("license", None, "20240115", "License set to 20240115"),
        ("outcome", None, "W-2", "Outcome set to W-2"),
        ("blocked_by", None, "W-2", "Now comes after Buy posts"),
        ("blocked_by", "W-2", None, "No longer comes after Buy posts"),
        ("place", None, "Back yard", "Place added: Back yard"),
        ("finish", "2026-12-20", "2027-01-05",
         "Finish date moved from Dec 20 to Jan 5"),
        ("target", "2026-12-20", None, "Target removed (was Dec 20)"),
        ("lead_time_days", "3", "9", "Lead time (days) changed from 3 to 9"),
        ("doer_party_id", None, str(OAK), "Doer set to Oak Fence Co"),
        ("decided_by", None, str(BOB.id), "Who decides changed from either of us to Bob"),
        ("decided_by", "both", None,
         "Who decides changed from both of us to either of us"),
    ],
)  # fmt: skip
def test_a_change_says_what_happened(
    field: str, old: str | None, new: str | None, said: str
) -> None:
    assert _said(_change(field, old, new)) == [(said,)]


def test_one_write_is_one_entry_led_by_its_main_change() -> None:
    assert _said(
        _change("notes", "Thin slab", "Thick slab"),
        _change("asked_on", None, "2026-12-14"),
        _change("waiting_on_party_id", None, str(OAK)),
        _change("finish", None, "2026-12-20", record_kind="item_date"),
        _change("finish_source", None, "the plan", record_kind="item_date"),
    ) == [
        (
            "Now waits on Oak Fence Co, asked Dec 14",
            "Notes changed",
            "Finish date set to Dec 20 (the plan)",
            "Thin slab → Thick slab",
        )
    ]


def test_fields_that_go_together_read_as_one_sentence() -> None:
    assert _said(
        _change("firm_due", None, "2026-12-20"),
        _change("firm_due_set_by_party_id", None, str(OAK)),
    ) == [("Firm due set to Dec 20, set by Oak Fence Co",)]
    assert _said(
        _change("firm_due", "2026-12-20", None),
        _change("firm_due_set_by_party_id", str(OAK), None),
    ) == [("Firm due removed (was Dec 20)",)]


def test_a_past_change_to_a_field_items_no_longer_have_reads_as_plain_words() -> None:
    assert _said(
        _change("firm_due", None, "2026-12-20"),
        _change("firm_due_set_by_party_id", None, str(OAK)),
        _change("miss_cost", None, "a late fee"),
    ) == [("Firm due set to Dec 20, set by Oak Fence Co", "If missed: a late fee")]
    assert _said(_change("miss_cost", "a late fee", None)) == [
        ("If missed: none (was a late fee)",)
    ]
    reviewed = review_words(
        WORDS,
        AgentWrite((_agent("miss_cost", None, "a late fee"),), made=False, moved=()),
    )
    assert reviewed.words == "If missed: a late fee"


@pytest.mark.parametrize(
    ("status", "into", "said"),
    [
        (("done", "merged"), (None, str(SHED)), "Merged into Build the shed"),
        (("merged", "done"), (str(SHED), None), "No longer merged into Build the shed"),
    ],
)
def test_a_merge_and_its_undo_say_only_that(
    status: tuple[str, str], into: tuple[str | None, str | None], said: str
) -> None:
    assert _said(_change("status", *status), _change("merged_into_id", *into)) == [
        (said,)
    ]


def test_an_item_made_from_a_capture_keeps_the_captured_words() -> None:
    source = "Captured by Bob on the daily notice, 2026-12-03"
    made = [
        _change("ref", None, "W-4", source=source),
        _change("title", None, "Pour the pad", source=source),
        _change("capture", None, "pad??", source=source),
    ]
    [entry] = word_history(WORDS, made).entries
    assert (entry.headline, entry.details) == (
        "Added",
        ("Filed from the Inbox: pad??",),
    )
    assert entry.by == f"Alice · {source}"


def test_an_undo_says_so() -> None:
    back = _change(
        "status", "on_hold", "open", why="Undid a change", reverses_change_id=uuid4()
    )
    [entry] = word_history(WORDS, [back]).entries
    assert (entry.headline, entry.details, entry.why) == (
        "Taken off hold",
        ("Undid an earlier change",),
        None,
    )


def test_notes_show_their_words_under_a_short_headline() -> None:
    long = "Thin slab.\n\nAsk twice."
    assert _said(_change("notes", None, long)) == [("Notes added", long)]
    assert _said(_change("notes", "Thin slab", None)) == [
        ("Notes removed", "Thin slab → none")
    ]


def test_an_entry_no_page_shows_is_left_out() -> None:
    assert word_history(WORDS, [_change("former_ids", None, "A-1")]).entries == ()


def test_a_place_with_the_same_number_in_a_new_group_is_not_said() -> None:
    said = _said(_change("priority", "must", "could"), _change("position", "0", "0"))
    assert said == _said(_change("priority", "must", "could"))


def test_an_agent_reads_as_its_persons_and_its_token_shows_once() -> None:
    history = word_history(
        WORDS,
        [
            _agent("status", "open", "dropped", 14),
            _agent("title", "Pour it", "Pour the pad", 13),
            _agent("target", None, "2026-12-20", 12, source="a call"),
            _change("status", "on_hold", "open", 11),
            _agent("notes", None, "Thick slab", 10, for_person_id=None),
        ],
    )
    assert [e.by for e in history.entries] == [
        "Alice's agent · from an email",
        "Alice's agent",
        "Alice's agent · from a call",
        "Alice",
        "An agent · from an email",
    ]
    assert history.agents_note == (
        "Agent changes came through “writer”, which calls itself “helper”."
    )
    assert word_history(WORDS, [_change("notes", None, "x")]).agents_note is None


def test_a_reason_the_app_filled_in_is_left_out() -> None:
    for why in (
        "Marked done on the Work page",
        "Changed on the Work page",
        "Added a decision on the Work page",
        "Added on the Work page",
        "Added a blocker",
        "Ended the place",
        "Filed a capture",
        "Undid a change",
        "Said no on the Work page",
        "Undid an answer on the Work page",
        "Undid a Done on the Work page",
        "Undid a Done on the Home page",
        "Marked done on the Home page",
        "Reordered on the Home page",
        "Ended the blocker",
        "Ended the link",
        "Ticked on the daily notice",
        "Unticked on the daily notice",
    ):
        assert given_reason(why) is None, why
    assert given_reason("Bob said so on the Work page") is not None
    assert given_reason("Bob said so on the Home page") is not None
    [entry] = word_history(WORDS, [_change("status", "open", "done")]).entries
    assert entry.why == "Rain all week"


@pytest.mark.parametrize(
    ("fields", "state"),
    [
        ({"state": "undone"}, "Undone"),
        ({"state": "withdrawn"}, "Withdrawn, not applied"),
        (
            {
                "state": "settled",
                "settled_by_person_id": BOB.id,
                "settled_outcome": "refused",
            },
            "Refused by Bob",
        ),
    ],
)
def test_a_change_that_did_not_simply_apply_says_so(
    fields: dict[str, object], state: str
) -> None:
    [entry] = word_history(WORDS, [_agent("status", "open", "done", **fields)]).entries
    assert entry.state == state


def test_a_write_to_review_keeps_its_exact_values() -> None:
    title = _agent("title", "Pour it", "Pour the pad")
    reviewed = review_words(
        WORDS,
        AgentWrite(
            (title, _agent("status", "open", "on_hold")),
            made=False,
            moved=(Moved("status", "on_hold", "done"),),
        ),
    )
    assert reviewed.words == "Title: Pour it → Pour the pad · Status: Open → On hold"
    assert reviewed.author == "writer (self-declared: helper)"
    [moved] = reviewed.moved
    assert (moved.agent_value, moved.current_value) == ("On hold", "Done")

    made = (
        _agent("ref", None, "W-4"),
        _agent("title", None, "Pour the pad"),
        _agent("owner_person_id", None, str(ALICE.id)),
        _agent("blocked_by", None, "W-2"),
    )
    added = review_words(WORDS, AgentWrite(made, made=True, moved=()))
    assert added.words == "Added with Owner: Alice · Blocker added"
