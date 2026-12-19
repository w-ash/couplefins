"""The home records: items, their dates and blockers, parties, places, phases,
and the change log.

An item is one kind with a ``type``: a project (work toward one result), a task (work one
party does; a milestone is a task with no length), a decision (a question, "pick one" or
"pick any"), or an option (one answer and the work it turns on). Promoting or demoting an
item changes its type, never its ref. Nothing is deleted: items end Done, Dropped, or
Merged; a blocker, an item's place, or a date ends by a recorded change.

The home records store no money figures (rule 9). ``area_key`` names an area of the outside
plan model.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import date, datetime
import re
from typing import Final, Literal, get_args
from uuid import UUID

from attrs import define

from src.domain.exceptions import NotFoundError, ValidationError

_ItemTypeValues = Literal["project", "task", "decision", "option"]
type ItemType = _ItemTypeValues
ITEM_TYPES: tuple[ItemType, ...] = get_args(_ItemTypeValues)

# People, or agents from a source, set these. Decisions add decided (a decider
# recorded it) and final (all agree); a chosen option is decided and an option
# not chosen is dropped. An absorbed item is merged.
_ItemStatusValues = Literal[
    "proposed", "open", "on_hold", "done", "dropped", "decided", "final", "merged"
]
type ItemStatus = _ItemStatusValues
ITEM_STATUSES: tuple[ItemStatus, ...] = get_args(_ItemStatusValues)
CLOSED_STATUSES: Final[frozenset[ItemStatus]] = frozenset({"done", "dropped", "merged"})
# Nothing is left to do or decide: the item is closed, or it is a decision Decided or
# Final, or the option chosen under one (only Choose makes an option Decided, and
# Reopen returns it to open). Every other item is open, Proposed included.
RESOLVED_STATUSES: Final = CLOSED_STATUSES | frozenset[ItemStatus]({"decided", "final"})
# Open and past Proposed: work still to do or decide. An item with any of these under
# it is not done.
UNFINISHED_STATUSES: Final[frozenset[ItemStatus]] = (
    frozenset(ITEM_STATUSES) - RESOLVED_STATUSES - {"proposed"}
)
# What the export and Choose take as open: past Proposed and not
# closed, with a decision Decided but not yet Final.
OPEN_STATUSES: Final = UNFINISHED_STATUSES | frozenset[ItemStatus]({"decided"})
# Open projects and decisions need an owner; these do not.
OWNERLESS_STATUSES: Final[frozenset[ItemStatus]] = frozenset({
    "proposed",
    "done",
    "dropped",
    "merged",
    "final",
})

_PickValues = Literal["one", "any"]
type Pick = _PickValues
PICKS: tuple[Pick, ...] = get_args(_PickValues)

# Who sees an item: the owners only, or outside viewers too (rule 10).
_SharedWithValues = Literal["owners", "viewers"]
type SharedWith = _SharedWithValues
SHARED_WITH: tuple[SharedWith, ...] = get_args(_SharedWithValues)

# How much a project matters within its phase: must, should, could, or won't do.
_PriorityValues = Literal["must", "should", "could", "wont"]
type Priority = _PriorityValues
PRIORITIES: tuple[Priority, ...] = get_args(_PriorityValues)

_DateKindValues = Literal["start", "finish", "booked", "started"]
type DateKind = _DateKindValues
DATE_KINDS: tuple[DateKind, ...] = get_args(_DateKindValues)

_PartyKindValues = Literal["person", "firm", "agency", "group", "agent", "other"]
type PartyKind = _PartyKindValues
PARTY_KINDS: tuple[PartyKind, ...] = get_args(_PartyKindValues)

_ActorKindValues = Literal["person", "agent", "import", "system"]
type ActorKind = _ActorKindValues
ACTOR_KINDS: tuple[ActorKind, ...] = get_args(_ActorKindValues)

# ``migration``: a change a migration made.
_ChannelValues = Literal["web", "chat", "mcp", "notice", "import", "migration"]
type Channel = _ChannelValues
CHANNELS: tuple[Channel, ...] = get_args(_ChannelValues)

# ``settled`` and ``withdrawn`` are history: changes once held for a person, settled by
# them or withdrawn when agent changes began to apply at once.
_ChangeStateValues = Literal["applied", "settled", "undone", "withdrawn"]
type ChangeState = _ChangeStateValues
CHANGE_STATES: tuple[ChangeState, ...] = get_args(_ChangeStateValues)

_SettledOutcomeValues = Literal["applied", "refused"]
type SettledOutcome = _SettledOutcomeValues
SETTLED_OUTCOMES: tuple[SettledOutcome, ...] = get_args(_SettledOutcomeValues)

REF_PREFIX: Final = "W-"

# ``decided_by`` of a decided or final decision whose decider the old record does not
# name. Only the v1.17 import set it; the rules read it as no rule (either person decides).
NOT_RECORDED: Final = "not_recorded"
# ``decided_by`` of a decision both people settle together.
BOTH: Final = "both"


def format_ref(ref: int) -> str:
    """The ref as agents see it, ``W-<n>``. Never shown on a page."""
    return f"{REF_PREFIX}{ref}"


def parse_ref(text: str) -> int | None:
    """``W-12`` or ``12`` as 12; None for anything else."""
    body = text.strip().upper().removeprefix(REF_PREFIX)
    return int(body) if body.isdigit() else None


# Fields set and cleared together (rule 5), each set with the rule it keeps.
TIED_FIELDS: Final[tuple[tuple[tuple[str, ...], str], ...]] = (
    (
        ("firm_due", "firm_due_set_by_party_id"),
        "A firm due names who set it",
    ),
    (
        ("waiting_on_party_id", "asked_on"),
        "Waiting on someone needs the date they were asked",
    ),
)


@define(frozen=True, slots=True, kw_only=True)
class Item:
    """One item. ``ref`` is permanent and never reused.

    A project has no parent and every other item has one, so every chain ends at a
    project (rule 3). Only projects and decisions have an owner; tasks and options take
    their parent's. A firm due names who set it, and waiting names the date asked
    (rule 5). A decision with a firm due has a fallback option (rule 6).
    """

    id: UUID
    ref: int
    type: ItemType
    title: str
    parent_id: UUID | None
    status: ItemStatus
    owner_person_id: UUID | None = None
    doer_party_id: UUID | None = None
    waiting_on_party_id: UUID | None = None
    asked_on: date | None = None
    expect_by: date | None = None
    target: date | None = None
    firm_due: date | None = None
    firm_due_set_by_party_id: UUID | None = None
    lead_time_days: int | None = None
    area_key: str | None = None
    shared_with: SharedWith | None = None
    notes: str = ""
    pick: Pick | None = None
    decided_by: str | None = None
    outcome: str | None = None
    fallback_option_id: UUID | None = None
    replaces_id: UUID | None = None
    merged_into_id: UUID | None = None
    # A project's phase and its priority within it; a step's place among its siblings.
    phase_id: UUID | None = None
    priority: Priority | None = None
    position: int | None = None
    created_at: datetime

    def __attrs_post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("An item needs a title")
        if (self.type == "project") != (self.parent_id is None):
            raise ValueError("A project has no parent, and every other item has one")
        if self.owner_person_id is not None and self.type not in {
            "project",
            "decision",
        }:
            raise ValueError("Only projects and decisions have an owner")
        if (
            self.type in {"project", "decision"}
            and self.status not in OWNERLESS_STATUSES
            and self.owner_person_id is None
        ):
            raise ValueError(f"An open {self.type} needs an owner")
        for names, rule in TIED_FIELDS:
            unset = [getattr(self, n) is None for n in names]
            if any(unset) and not all(unset):
                raise ValueError(rule)
        if (self.type == "decision") != (self.pick is not None):
            raise ValueError("A decision is pick one or pick any, and only a decision")
        if (
            self.type == "decision"
            and self.firm_due
            and self.fallback_option_id is None
        ):
            raise ValueError("A decision with a firm due needs a fallback option")
        if self.status == "final" and self.type != "decision":
            raise ValueError("Only a decision is final")
        if self.status == "decided" and self.type not in {"decision", "option"}:
            raise ValueError("Only a decision or option is decided")
        if (self.status == "merged") != (
            self.merged_into_id is not None
        ) or self.merged_into_id == self.id:
            raise ValueError("A merged item names the other item it was merged into")
        if self.lead_time_days is not None and self.lead_time_days < 0:
            raise ValueError("Lead time cannot be negative")
        check_order(self)

    @property
    def is_closed(self) -> bool:
        return self.status in CLOSED_STATUSES

    @property
    def is_resolved(self) -> bool:
        """Whether nothing is left to do or decide on the item (``RESOLVED_STATUSES``).
        An item not resolved is open."""
        return self.status in RESOLVED_STATUSES


def survivor(item_id: UUID, items: Mapping[UUID, Item]) -> UUID:
    """The item ``item_id`` was merged into, through every merge; itself when it was not
    merged."""
    seen: set[UUID] = set()
    item = items.get(item_id)
    while item is not None and item.merged_into_id is not None and item.id not in seen:
        seen.add(item.id)
        item_id = item.merged_into_id
        item = items.get(item_id)
    return item_id


def check_decider(item: Item, person_ids: Iterable[UUID]) -> None:
    """Raise ValueError unless the item's decider is none (either person), both, not
    recorded, or one of ``person_ids``, and only a decision has one."""
    if item.decided_by is None:
        return
    if item.type != "decision":
        raise ValueError("Only a decision has a decider")
    if item.decided_by not in {BOTH, NOT_RECORDED, *map(str, person_ids)}:
        raise ValueError(
            f"A decider is either person (none), {BOTH}, or one person's id; "
            f"not {item.decided_by!r}"
        )


def parent_refusal(parent: Item | None, status: ItemStatus) -> str | None:
    """Why an item may not have ``status`` under ``parent``; None when it may. Work
    not closed sits under no merged item."""
    if (
        parent is not None
        and parent.status == "merged"
        and status not in CLOSED_STATUSES
    ):
        return "That parent was merged into another item"
    return None


def check_parent(
    item_type: ItemType, parent: Item | None, status: ItemStatus = "open"
) -> None:
    """Raise ValueError unless a project has no parent, any other item has one, an
    option sits under a decision, and the status suits the parent (``parent_refusal``)."""
    if (item_type == "project") != (parent is None):
        raise ValueError("A project has no parent, and every other item has one")
    if item_type == "option" and (parent is None or parent.type != "decision"):
        raise ValueError("An option sits under a decision")
    if refusal := parent_refusal(parent, status):
        raise ValueError(refusal)


def check_order(item: Item) -> None:
    """Raise ValueError unless only a project has a phase and a priority, and only an
    item under another has a position, never negative."""
    if item.type != "project" and (
        item.phase_id is not None or item.priority is not None
    ):
        raise ValueError("Only a project has a phase and a priority")
    if item.parent_id is None and item.position is not None:
        raise ValueError("Only an item under another has a position")
    if item.position is not None and not 0 <= item.position <= POSITION_MAX:
        raise ValueError(f"A position is 0 to {POSITION_MAX}")


def check_not_inside_itself(
    record_id: UUID, parent_of: Mapping[UUID, UUID | None], what: str
) -> None:
    """Raise ValueError when following ``parent_of`` up from the record comes back to
    it: a place inside itself, or a party a member of itself."""
    seen = {record_id}
    parent = parent_of.get(record_id)
    while parent is not None:
        if parent in seen:
            raise ValueError(f"A {what} cannot be inside itself")
        seen.add(parent)
        parent = parent_of.get(parent)


def check_fallback(item: Item, fallback: Item | None) -> None:
    """Raise ValueError unless the item's fallback, if it has one, is one of its own
    options."""
    if item.fallback_option_id is not None and (
        fallback is None or fallback.parent_id != item.id or fallback.type != "option"
    ):
        raise ValueError("A fallback is one of the decision's own options")


def ancestors(item: Item, items: Mapping[UUID, Item]) -> list[Item]:
    """The items above ``item``, nearest first. The walk stops at a missing parent or a loop."""
    chain: list[Item] = []
    seen = {item.id}
    node = items.get(item.parent_id) if item.parent_id else None
    while node is not None and node.id not in seen:
        chain.append(node)
        seen.add(node.id)
        node = items.get(node.parent_id) if node.parent_id else None
    return chain


def item_path(item: Item) -> str:
    """Where the item opens on the Home pages: its own page; an option, which has
    none, on its decision's."""
    if item.type == "option" and item.parent_id is not None:
        return f"/home/decisions/{item.parent_id}"
    return f"/home/{item.type}s/{item.id}"


def owner_source(item: Item, items: Mapping[UUID, Item]) -> Item | None:
    """The item whose owner the item has: itself, else the nearest up its parents
    with an owner."""
    return next((n for n in [item, *ancestors(item, items)] if n.owner_person_id), None)


def owner_of(item: Item, items: Mapping[UUID, Item]) -> UUID | None:
    """The item's owner: its own, else the nearest owner up its parents."""
    source = owner_source(item, items)
    return source.owner_person_id if source else None


def children(parent_id: UUID, items: Iterable[Item]) -> list[Item]:
    """The items directly under ``parent_id``, in ``items`` order."""
    return [i for i in items if i.parent_id == parent_id]


def by_parent(items: Iterable[Item]) -> dict[UUID | None, list[Item]]:
    """The items directly under each parent, in ``items`` order."""
    under: dict[UUID | None, list[Item]] = {}
    for i in items:
        under.setdefault(i.parent_id, []).append(i)
    return under


def descendants(root_id: UUID, items: Iterable[Item]) -> list[Item]:
    """Every item under ``root_id`` as an outline: each child, in ``items`` order, then
    everything under that child."""
    return outline(root_id, by_parent(items))


def outline(root_id: UUID, under: Mapping[UUID | None, Sequence[Item]]) -> list[Item]:
    """``descendants`` from the items under each parent (``by_parent``)."""

    def walk(parent_id: UUID) -> list[Item]:
        return [x for kid in under.get(parent_id, ()) for x in (kid, *walk(kid.id))]

    return walk(root_id)


@define(frozen=True, slots=True, kw_only=True)
class ItemDate:
    """One of an item's dates, with its source and when it was last confirmed."""

    id: UUID
    item_id: UUID
    kind: DateKind
    value: date | None
    source: str
    confirmed_on: date | None


@define(frozen=True, slots=True, kw_only=True)
class Blocker:
    """``blocker_id`` blocks ``item_id`` while ``ended_change_id`` is None."""

    id: UUID
    item_id: UUID
    blocker_id: UUID
    added_change_id: UUID | None
    ended_change_id: UUID | None

    def __attrs_post_init__(self) -> None:
        if self.item_id == self.blocker_id:
            raise ValueError("An item cannot block itself")

    @property
    def is_active(self) -> bool:
        return self.ended_change_id is None


@define(frozen=True, slots=True, kw_only=True)
class Party:
    """A person, firm, agency, group, or agent: one record whatever part it plays.

    ``person_id`` links a party to one of the two people who use the app, so a task
    whose doer is that party reaches their list. ``merged_into_id`` names the party a
    duplicate was merged into: the duplicate is retired, and nothing names it.
    """

    id: UUID
    name: str
    kind: PartyKind
    other_names: tuple[str, ...] = ()
    member_of_id: UUID | None = None
    reach_by_id: UUID | None = None
    trade: str | None = None
    license: str | None = None
    referred_by_id: UUID | None = None
    person_id: UUID | None = None
    merged_into_id: UUID | None = None

    def __attrs_post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A party needs a name")
        if self.merged_into_id == self.id:
            raise ValueError("A party merges into another party")


def people_of(party: Party, parties: Iterable[Party]) -> list[UUID]:
    """The household people a party stands for: its own person, else its members'
    people (sorted), else none."""
    if party.person_id is not None:
        return [party.person_id]
    return sorted(
        (p.person_id for p in parties if p.member_of_id == party.id and p.person_id),
        key=str,
    )


@define(frozen=True, slots=True, kw_only=True)
class Place:
    """A named place, part of another place, in at most one area."""

    id: UUID
    name: str
    other_names: tuple[str, ...] = ()
    part_of_id: UUID | None = None
    area_key: str | None = None

    def __attrs_post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A place needs a name")
        if self.part_of_id == self.id:
            raise ValueError("A place cannot be part of itself")


# The largest position the database holds (a 32-bit integer).
POSITION_MAX: Final = 2**31 - 1


@define(frozen=True, slots=True, kw_only=True)
class Phase:
    """A stage of the household's work, in order by ``position``, with an optional
    start and end date. Projects name the phase they belong to."""

    id: UUID
    name: str
    position: int
    starts_on: date | None = None
    ends_on: date | None = None

    def __attrs_post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("A phase needs a name")
        if not 0 <= self.position <= POSITION_MAX:
            raise ValueError(f"A position is 0 to {POSITION_MAX}")
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValueError("A phase ends on or after the day it starts")


def finished_phases(items: Iterable[Item]) -> frozenset[UUID]:
    """The phases done with: a project names each, and each project in it is closed
    (``CLOSED_STATUSES``). A phase no project names is not finished."""
    closed: dict[UUID, bool] = {}
    for i in items:
        if i.phase_id is not None:
            closed[i.phase_id] = closed.get(i.phase_id, True) and (
                i.status in CLOSED_STATUSES
            )
    return frozenset(phase for phase, done in closed.items() if done)


def fold_name(name: str) -> str:
    """A name as names are matched: case and outer spaces ignored."""
    return name.strip().casefold()


def names_of(record: Party | Place | Phase) -> set[str]:
    """A record's name and, for a party or place, its other names, folded. A merged
    party holds none: the party it was merged into has them."""
    if isinstance(record, Party) and record.merged_into_id is not None:
        return set()
    others = () if isinstance(record, Phase) else record.other_names
    return {fold_name(n) for n in (record.name, *others)}


def named_record[R: (Party, Place, Phase)](
    records: Iterable[R], key: str, what: str
) -> R:
    """The record whose id, name, or one of whose other names is ``key``.

    Raise NotFoundError when none fits, and ValidationError when several fit.
    """
    folded = fold_name(key)
    fits = [r for r in records if str(r.id) == folded or folded in names_of(r)]
    if not fits:
        raise NotFoundError(f"No {what} {key}")
    if len(fits) > 1:
        raise ValidationError(
            f"{len(fits)} records are named {key}: give the {what}'s id "
            f"({', '.join(sorted(str(r.id) for r in fits))})"
        )
    return fits[0]


@define(frozen=True, slots=True, kw_only=True)
class ItemPlace:
    """An item at a place, until a change ends it."""

    id: UUID
    item_id: UUID
    place_id: UUID
    ended_change_id: UUID | None = None


AGENT_LABEL_MAX: Final = 40
_AGENT_LABEL: Final = re.compile(
    rf"[A-Za-z0-9][A-Za-z0-9 ._-]{{0,{AGENT_LABEL_MAX - 1}}}"
)


def check_agent_label(raw: object) -> str | None:
    """The label an agent sends with a write, trimmed; None when it sends none.

    The label is self-declared: nothing checks it, so it tells apart agents that
    share one token but proves nothing about who wrote. Raise ValidationError for a
    label that is not text, longer than 40 characters, or has characters other than
    letters, digits, spaces, dots, dashes, and underscores.
    """
    if raw is None:
        return None
    label = raw.strip() if isinstance(raw, str) else None
    if label is not None and not label:
        return None
    if label is None or _AGENT_LABEL.fullmatch(label) is None:
        raise ValidationError(
            f"agent_label is 1-{AGENT_LABEL_MAX} letters, digits, spaces, dots, "
            "dashes, or underscores, starting with a letter or digit"
        )
    return label


@define(frozen=True, slots=True, kw_only=True)
class Change:
    """One field changed on one record (rule 8).

    Values are text: dates ISO, ids as strings, None as null. ``value_read`` is the
    value the writer saw before writing, when it said so. ``agent_label`` is the label
    an agent declared for itself; it is not proof of who wrote.
    """

    id: UUID
    at: datetime
    actor_kind: ActorKind
    person_id: UUID | None
    for_person_id: UUID | None
    token_name: str | None
    role: str | None
    channel: Channel
    record_kind: str
    record_id: UUID
    field: str
    value_read: str | None
    old_value: str | None
    new_value: str | None
    why: str
    source: str | None
    state: ChangeState
    reverses_change_id: UUID | None = None
    # A held change, once settled: who settled it, when, and whether it applied.
    settled_by_person_id: UUID | None = None
    settled_at: datetime | None = None
    settled_outcome: SettledOutcome | None = None
    agent_label: str | None = None

    def __attrs_post_init__(self) -> None:
        if self.at.tzinfo is None:
            raise ValueError("A change's time names its offset")
        if not self.why.strip():
            raise ValueError("Every change says why")
        if self.actor_kind == "agent" and not (self.source or "").strip():
            raise ValueError("An agent's change names its source")
        if self.agent_label is not None and self.actor_kind != "agent":
            raise ValueError("Only an agent's change has an agent label")

    def author(self, person_name: str | None) -> str:
        """Who made the change, in words: the person's name, else the token's name
        with the agent's self-declared label, else the actor kind."""
        if person_name:
            return person_name
        if self.token_name and self.agent_label:
            return f"{self.token_name} (self-declared: {self.agent_label})"
        return self.token_name or self.actor_kind


def by_write(changes: Iterable[Change]) -> list[tuple[Change, ...]]:
    """The changes grouped by the write that made them, in the order of each write's
    first change. A person reads one write to one record as one change: a new record
    with the fields it was made with, or the fields one write moved together.

    One write records all its changes at one time, by one actor (``ChangeRecorder``).
    """
    found: dict[tuple[object, ...], list[Change]] = {}
    for c in changes:
        key = (
            c.record_kind,
            c.record_id,
            c.at,
            c.actor_kind,
            c.token_name,
            c.person_id,
        )
        found.setdefault(key, []).append(c)
    return [tuple(write) for write in found.values()]


def makes_record(write: Iterable[Change]) -> bool:
    """Whether the write made its record: it gave the record its ref."""
    return any(c.field == "ref" and c.old_value is None for c in write)


def proposes(write: tuple[Change, ...]) -> bool:
    """Whether the write made its item as Proposed. A person answers that write as a
    proposal, with Yes or No, so it is not an agent change to review or undo."""
    return makes_record(write) and any(
        c.field == "status" and c.new_value == "proposed" for c in write
    )


@define(frozen=True, slots=True, kw_only=True)
class Capture:
    """A thought a person captured on their phone, waiting to be filed as an item or
    dismissed with a reason. Nothing is deleted."""

    id: UUID
    person_id: UUID
    text: str
    captured_at: datetime
    event_id: str | None = None
    filed_item_id: UUID | None = None
    dismissed_reason: str | None = None

    def __attrs_post_init__(self) -> None:
        if not self.text.strip():
            raise ValueError("A capture needs words")
        if self.filed_item_id is not None and self.dismissed_reason is not None:
            raise ValueError("A capture is filed or dismissed, not both")

    @property
    def is_open(self) -> bool:
        return self.filed_item_id is None and self.dismissed_reason is None
