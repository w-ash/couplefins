"""The change log in words: one record's history, and the agent changes to review.

A record's history is a list of entries, newest first. An entry is what one write did:
what happened ("Dropped", "Now waits on Oak Fence Co, asked Dec 3"), why, who made it,
and where it came from. A new record reads "Added" with no list of its fields. An agent
reads as the person it acts for ("Alice's agent"); its token and the label it declared
for itself are one note for the whole list. A source the entry above already names, and
a reason the app filled in, are left out.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
from itertools import groupby
import re
from typing import Final
from uuid import UUID

from attrs import define

from src.application.use_cases._shared.household_clock import household_time
from src.application.use_cases.home.reads import HomeRead
from src.application.use_cases.home.undo import AgentWrite, agent_changes_for
from src.application.use_cases.home.undo_records import adds_record
from src.domain.entities.home import (
    BOTH,
    DATE_KINDS,
    NOT_RECORDED,
    RESOLVED_STATUSES,
    Change,
    Item,
    format_ref,
    makes_record,
)
from src.domain.home_status import day_text
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

# Fields the log keeps that no page shows: refs, and refs moved by a merge.
_HIDDEN: Final = frozenset({"ref", "former_ids"})

_FIELD_LABELS: Final[Mapping[str, str]] = {
    "parent_id": "Under",
    "owner_person_id": "Owner",
    "doer_party_id": "Doer",
    "waiting_on_party_id": "Waiting on",
    "expect_by": "Expected by",
    "firm_due_set_by_party_id": "Firm due set by",
    "miss_cost": "A miss costs",
    "lead_time_days": "Lead time (days)",
    "area_key": "Area",
    "decided_by": "Who decides",
    "fallback_option_id": "Fallback",
    "merged_into_id": "Merged into",
    "replaces_id": "Replaces",
    "blocked_by": "Blocker",
    "member_of_id": "Member of",
    "reach_by_id": "Reach through",
    "referred_by_id": "Referred by",
    "person_id": "Person",
    "part_of_id": "Part of",
    "phase_id": "Phase",
    "position": "Order",
    **{
        f"{kind}{suffix}": f"{kind.capitalize()} date{words}"
        for kind in DATE_KINDS
        for suffix, words in (
            ("", ""),
            ("_source", " source"),
            ("_confirmed_on", " confirmed"),
        )
    },
}

STATUS_LABELS: Final[Mapping[str, str]] = {
    "proposed": "Proposed",
    "open": "Open",
    "on_hold": "On hold",
    "done": "Done",
    "dropped": "Dropped",
    "decided": "Decided",
    "final": "Final",
    "merged": "Merged",
}

# A status change, as what happened.
STATUS_WORDS: Final[Mapping[str, str]] = {
    "open": "Set open",
    "on_hold": "Put on hold",
    "done": "Marked done",
    "dropped": "Dropped",
    "decided": "Decided",
    "final": "Confirmed",
    "merged": "Merged",
    "proposed": "Proposed",
}

# The words for the stored values of a field that holds a choice.
TYPE_WORDS: Final[Mapping[str, str]] = {
    "project": "Project",
    "task": "Task",
    "decision": "Decision",
    "option": "Option",
}

_VALUES: Final[Mapping[str, Mapping[str, str]]] = {
    "status": STATUS_LABELS,
    "type": TYPE_WORDS,
    "pick": {"one": "pick one", "any": "pick any"},
    "decided_by": {
        "": "either of us",
        BOTH: "both of us",
        NOT_RECORDED: "not recorded",
    },
}

# Fields that hold a day. Any other text is shown as written, even one that looks like
# a day.
_DAYS: Final = frozenset({
    "asked_on",
    "expect_by",
    "target",
    "firm_due",
    "starts_on",
    "ends_on",
    *DATE_KINDS,
    *(f"{kind}_confirmed_on" for kind in DATE_KINDS),
})

# What leads an entry that changed several fields.
_LEADS: Final = ("status", "waiting_on_party_id", "title", "parent_id")

# Fields the sentence of another field carries when one write changed both.
_CARRIED: Final[Mapping[str, str]] = {
    "asked_on": "waiting_on_party_id",
    "status": "merged_into_id",
    "firm_due_set_by_party_id": "firm_due",
    "miss_cost": "firm_due",
} | {
    f"{kind}{suffix}": kind
    for kind in DATE_KINDS
    for suffix in ("_source", "_confirmed_on")
}

# A reason the app filled in because the writer gave none.
_STOCK_REASON: Final = re.compile(
    r"(Marked done|Changed|Added( an? \w+)?|Said (yes|no)|Undid an answer"
    r"|Undid a Done|Ticked|Unticked|Captured) on the (Work page|Home page|daily notice)"
    r"|(Added a|Ended the) (blocker|place)|Ended the link|Filed a capture|Undid a change"
)


def dotted(*parts: str | None) -> str:
    """The parts that are set, joined by middle dots."""
    return " · ".join(p for p in parts if p)


def given_reason(why: str) -> str | None:
    """The reason someone gave for a change; None for one the app filled in."""
    return None if _STOCK_REASON.fullmatch(why) else why


def day_of(value: date, now: datetime) -> str:
    """A day in words, as of ``now``; a time by the day it falls on in ``now``'s zone."""
    if isinstance(value, datetime):
        value = value.astimezone(now.tzinfo).date()
    return day_text(value, now.date())


@define(frozen=True, slots=True)
class LogWords:
    """Words for the change log's values: ``names`` holds the name of every record by
    its id, and of every item by its ref."""

    names: Mapping[str, str]
    now: datetime

    def person(self, person_id: UUID | None) -> str | None:
        return self.names.get(str(person_id)) if person_id else None

    def value(self, field: str, value: str | None) -> str:
        """A stored value in words: names for ids, labels for choices, days as days."""
        text = value or ""
        if known := _VALUES.get(field, {}).get(text):
            return known
        if text and field in _DAYS:
            return self._day(text)
        if field.endswith("_id") or field in {"blocked_by", "decided_by"}:
            return self.names.get(text) or text or "none"
        return text or "none"

    def _day(self, text: str) -> str:
        """A stored day in words. The import kept the old record's own text, which may
        be no date ("mid-December"); that shows as written."""
        try:
            return day_of(date.fromisoformat(text), self.now)
        except ValueError:
            return text

    def label(self, field: str) -> str:
        return _FIELD_LABELS.get(field) or field.replace("_", " ").capitalize()

    def fields(self, change: Change) -> str | None:
        """One change as its field and values, "Title: Old → New". None for a field no
        page shows, and for an empty field of a new record."""
        if change.field in _HIDDEN or not (change.old_value or change.new_value):
            return None
        if change.field == "blocked_by":
            return "Blocker added" if change.new_value else "Blocker removed"
        label = self.label(change.field)
        to = self.value(change.field, change.new_value)
        if change.old_value is None:
            return f"{label}: {to}"
        return f"{label}: {self.value(change.field, change.old_value)} → {to}"

    def author(self, change: Change) -> str:
        """Who made the change: a person, or an agent as the person it acts for."""
        if change.actor_kind == "agent":
            person = self.person(change.for_person_id)
            return f"{person}'s agent" if person else "An agent"
        if change.actor_kind == "import":
            return "The import"
        return self.person(change.person_id) or "The app"

    def state(self, change: Change) -> str | None:
        """Where a change stands when it did not simply apply."""
        match change.state:
            case "withdrawn":
                return "Withdrawn, not applied"
            case "undone":
                return "Undone"
            case "settled":
                did = "Refused" if change.settled_outcome == "refused" else "Applied"
                who = self.person(change.settled_by_person_id) or "either of us"
                return f"{did} by {who}"
            case _:
                return None

    def happened(self, change: Change, write: Mapping[str, Change]) -> str:
        """One change as what happened, with what ``write`` changed beside it."""
        field, old, new = change.field, change.old_value, change.new_value
        if field == "status":
            return _status_moved(old, new)
        if field == "title" and old:
            return f"Renamed from “{old}” to “{new}”"
        if field == "notes":
            return (
                "Notes added"
                if not old
                else "Notes changed"
                if new
                else "Notes removed"
            )
        return self._set_or_cleared(field, old, new) + self._beside(field, write)

    def _set_or_cleared(self, field: str, old: str | None, new: str | None) -> str:
        before, after = self.value(field, old), self.value(field, new)
        set_words, cleared_words = _SENTENCES.get(field, (None, None))
        if set_words and cleared_words:
            if not new:
                return cleared_words.format(before)
            return set_words.format(after) + (f" (was {before})" if old else "")
        label = self.label(field)
        if field == "decided_by" or (old and new):
            verb = "moved" if field in _DAYS else "changed"
            return f"{label} {verb} from {before} to {after}"
        return f"{label} set to {after}" if new else f"{label} removed (was {before})"

    def _beside(self, field: str, write: Mapping[str, Change]) -> str:
        """What the write's other changes add to a field's sentence (``_CARRIED``): the
        day an ask was made, who set a firm due and what a miss costs, or a date's
        source."""

        def also(other: str) -> str | None:
            change = write.get(other)
            return (
                self.value(other, change.new_value)
                if change and change.new_value
                else None
            )

        if field == "waiting_on_party_id":
            asked = also("asked_on")
            return f", asked {asked}" if asked else ""
        if field == "firm_due":
            by, cost = also("firm_due_set_by_party_id"), also("miss_cost")
            return (f", set by {by}" if by else "") + (
                f"; a miss costs {cost}" if cost else ""
            )
        source = also(f"{field}_source")
        return f" ({source})" if source else ""


# Fields that read as a sentence of their own: set, then cleared.
_SENTENCES: Final[Mapping[str, tuple[str, str]]] = {
    "waiting_on_party_id": ("Now waits on {}", "No longer waits on {}"),
    "parent_id": ("Moved under {}", "Moved out from under {}"),
    "blocked_by": ("Now comes after {}", "No longer comes after {}"),
    "place": ("Place added: {}", "Place removed: {}"),
    "capture": ("Filed from a capture: {}", "Filing undone: {}"),
    "firm_due_set_by_party_id": ("Firm due now set by {}", "Firm due set by no one"),
    "miss_cost": ("A miss now costs {}", "A miss no longer costs {}"),
    "merged_into_id": ("Merged into {}", "No longer merged into {}"),
}


def _status_moved(old: str | None, new: str | None) -> str:
    if new == "open" and old in RESOLVED_STATUSES:
        return "Reopened"
    if new == "open" and old == "on_hold":
        return "Taken off hold"
    if new == "open" and old == "proposed":
        return "Agreed to"
    if new == "final" and old != "decided":
        return "Decided"
    if new == "final":
        # The other person confirmed the choice, or chose again.
        return "Made final"
    return STATUS_WORDS.get(new or "", "Status changed")


@define(frozen=True, slots=True)
class HistoryEntry:
    """What one write did to the record.

    ``headline`` is the main thing it did and ``details`` the rest; ``why`` is the
    reason given, if one was; ``by`` who made it and, unless the entry above says the
    same, its source; ``state`` where it stands when it did not simply apply;
    ``changes`` the field changes behind the words.
    """

    at: datetime
    day: str
    headline: str
    details: tuple[str, ...]
    why: str | None
    by: str
    state: str | None
    changes: tuple[Change, ...]


@define(frozen=True, slots=True)
class History:
    """A record's entries, newest first, and one note that names the tokens its agent
    changes came through."""

    entries: tuple[HistoryEntry, ...]
    agents_note: str | None


def _said(words: LogWords, write: Sequence[Change]) -> tuple[str, ...]:
    """What the write did, the main thing first. Empty when no page shows any of it."""
    by_field = {c.field: c for c in write}
    if makes_record(write) or adds_record(tuple(write)):
        made = {field: c.new_value for field, c in by_field.items()}
        capture = made.get("capture")
        return (
            "Proposed" if made.get("status") == "proposed" else "Added",
            *(
                (words.happened(by_field["capture"], by_field),)
                if capture and capture != made.get("title")
                else ()
            ),
        )
    shown = sorted(
        (
            c
            for c in write
            if c.field not in _HIDDEN
            and (c.old_value or c.new_value)
            and _CARRIED.get(c.field) not in by_field
        ),
        key=lambda c: _LEADS.index(c.field) if c.field in _LEADS else len(_LEADS),
    )
    said = [words.happened(c, by_field) for c in shown]
    notes = by_field.get("notes")
    if notes and notes.old_value:
        said.append(f"{notes.old_value} → {notes.new_value or 'none'}")
    elif notes and notes.new_value:
        said.append(notes.new_value)
    if said and any(c.reverses_change_id for c in write):
        said.append("Undid an earlier change")
    return tuple(said)


def _agents_note(changes: Sequence[Change]) -> str | None:
    """Which tokens agent changes came through, and what each agent calls itself. The
    label is the agent's own word, not proof of who wrote."""
    labels: dict[str, list[str]] = {}
    for c in changes:
        if c.actor_kind == "agent" and c.token_name:
            found = labels.setdefault(c.token_name, [])
            if c.agent_label and c.agent_label not in found:
                found.append(c.agent_label)
    if not labels:
        return None
    named = (
        f"“{token}”"
        + (
            f", which calls itself {' and '.join(f'“{x}”' for x in called)}"
            if called
            else ""
        )
        for token, called in labels.items()
    )
    return f"Agent changes came through {'; '.join(named)}."


def word_history(words: LogWords, changes: Sequence[Change]) -> History:
    """The record's changes, newest first, as entries. Changes made together, with one
    reason and one standing, are one entry."""

    def key(c: Change) -> tuple[object, ...]:
        return (c.at, words.author(c), c.token_name, c.why, words.state(c))

    entries: list[HistoryEntry] = []
    shown: list[Change] = []
    above: str | None = None
    for _, group in groupby(changes, key):
        write = tuple(group)
        said = _said(words, write)
        if not said:
            continue
        first = write[0]
        source = first.source
        # A capture's source is already a phrase ("Captured on the daily notice, …").
        cited = source if source and source.startswith("Captured") else f"from {source}"
        entries.append(
            HistoryEntry(
                at=first.at,
                day=day_of(first.at, words.now),
                headline=said[0],
                details=said[1:],
                why=given_reason(first.why),
                by=dotted(
                    words.author(first),
                    cited if source and source != above else None,
                ),
                state=words.state(first),
                changes=write,
            )
        )
        shown.extend(write)
        above = source
    return History(tuple(entries), _agents_note(shown))


def record_names(names: Mapping[UUID, str], items: Iterable[Item]) -> dict[str, str]:
    """The names the log's values read: each record's by its id (``names``, of people,
    parties, places, and phases), and each item's title by its id and its ref."""
    found = {str(record_id): name for record_id, name in names.items()}
    for i in items:
        found[str(i.id)] = found[format_ref(i.ref)] = i.title
    return found


def read_words(read: HomeRead) -> LogWords:
    """The words for the log, with the names a home read holds."""
    named = (*read.parties.values(), *read.places.values(), *read.phases)
    names = {**read.names, **{r.id: r.name for r in named}}
    return LogWords(record_names(names, read.items.values()), read.now)


async def log_words(
    uow: UnitOfWorkProtocol, items: Sequence[Item] | None = None
) -> LogWords:
    """The words for the log, with every name the home records know now; a caller
    that holds every item passes them in."""
    items = await uow.items.list_all() if items is None else items
    named = (
        *await uow.persons.get_all(),
        *await uow.parties.list_all(),
        *await uow.places.list_all(),
        *await uow.phases.list_all(),
    )
    return LogWords(
        record_names({r.id: r.name for r in named}, items), household_time()
    )


async def history_in_words(uow: UnitOfWorkProtocol, record_id: UUID) -> History:
    """A record's history for a page."""
    return word_history(
        await log_words(uow), await uow.changes.list_for_records([record_id])
    )


@define(frozen=True, slots=True)
class MovedWords:
    """A field an agent set that holds another value now, in words."""

    field: str
    agent_value: str
    current_value: str


@define(frozen=True, slots=True)
class ReviewedWrite:
    """An agent write to review: ``words`` says what it changed, field by field, so its
    reviewer sees the exact values; ``author`` names its token."""

    write: AgentWrite
    words: str
    author: str
    moved: tuple[MovedWords, ...]


def review_words(words: LogWords, write: AgentWrite) -> ReviewedWrite:
    """The write in words. One that made its item reads "Added with" its other fields:
    the title is the line's name."""
    said = dotted(
        *(
            words.fields(c)
            for c in write.changes
            if not (write.made and c.field == "title")
        )
    )
    if write.made:
        said = f"Added with {said}" if said else "Added"
    first = write.changes[0]
    return ReviewedWrite(
        write,
        said,
        first.author(words.person(first.person_id)),
        tuple(
            MovedWords(
                m.field,
                words.value(m.field, m.agent_value),
                words.value(m.field, m.current_value),
            )
            for m in write.moved
        ),
    )


async def agent_changes_in_words(
    uow: UnitOfWorkProtocol, person_id: UUID
) -> list[ReviewedWrite]:
    """The agent writes this person reviews (``agent_changes_for``), in words."""
    words = await log_words(uow)
    return [review_words(words, w) for w in await agent_changes_for(uow, person_id)]
