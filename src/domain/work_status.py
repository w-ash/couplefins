"""Computed states, never stored: each item's state, each project's health, each
decision's decide-by, and the self-clearing flags.

Like ``obligation_status``, everything here is computed on each read from the records and
today's date, so it stays true with no one keeping it.

- A task (or option) takes the first state that is true of it, in this order: its
  status when done, dropped, merged, or Proposed; inactive while the option above it is
  pending or not chosen; late once its firm due passed (a firm due is set outside and a
  miss costs, so nothing hides it); on hold; blocked while a blocker on it or above it
  is unresolved; late once its finish date passed (blocked work slips its own plan, and
  its ``not_confirmed`` flag names the date); waiting while it waits on a party;
  underway once it has a started date; else ready.
- An open decision is late once its firm due passed, else blocked while a blocker on it
  or above it is unresolved, else open.
- A project is not started, underway, or done (done only by its status, which needs
  nothing open under it). Its health is late, at risk (forecast past target), "not
  known" (with the count of undated open tasks, or live open work with no finish date
  under it; settled decisions, chosen options, and work under options not chosen do not
  count), or on track.
- A decision's decide-by is its one date: the earliest of its own target, its own firm
  due, and the start (or firm due) of what it blocks or turns on, less that work's lead
  time.
- Flags clear themselves: ``firm_due_passed`` (an open item's firm due passed),
  ``no_news`` (underway, no change for 14 days), ``not_confirmed``
  (a planned date passed and was not confirmed since: a finish or booked date, or a start
  date while the work has not started; a started date is a fact and never flags),
  ``waiting_overdue`` (past expect-by, or 14 days since asked with no expect-by; its
  words start with the ask, "Waits on <party>, asked <date>"),
  ``started_unchosen`` (work already started or done under an option that is pending or
  not chosen, as after a decision is reopened). Each flag has one wording, which names
  the date that passed and the next step; pages and notices show that wording.
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Final, Literal
from uuid import UUID

from attrs import define, evolve

from src.domain.entities.work import (
    UNFINISHED_STATUSES,
    DateKind,
    ItemDate,
    Party,
    WorkItem,
    WorkLink,
    ancestors,
    children,
    descendants,
    survivor,
)

type ItemState = Literal[
    "proposed",
    "on_hold",
    "inactive",
    "blocked",
    "waiting",
    "ready",
    "underway",
    "late",
    "open",
    "decided",
    "final",
    "not_started",
    "done",
    "dropped",
    "merged",
]
type Health = Literal["on_track", "at_risk", "late", "not_known"]
type Flag = Literal[
    "firm_due_passed",
    "no_news",
    "not_confirmed",
    "waiting_overdue",
    "started_unchosen",
]

NO_NEWS_AFTER: Final = timedelta(days=14)
WAITING_RESURFACES_AFTER: Final = timedelta(days=14)
# Planned dates, in the order a passed one is named.
_PLANNED: Final[Mapping[DateKind, str]] = {
    "finish": "Finish",
    "booked": "Booked",
    "start": "Start",
}


def day_text(day: date, today: date) -> str:
    """A date in words, "Dec 3", with the year when it is not this year."""
    text = f"{day:%b} {day.day}"
    return text if day.year == today.year else f"{text}, {day.year}"


def ask_text(party: str, asked_on: date, today: date) -> str:
    """An ask in words, "Waits on Oak Fence Co, asked Dec 3": every page, flag, and
    notice says an ask this way."""
    return f"Waits on {party}, asked {day_text(asked_on, today)}"


@define(frozen=True, slots=True)
class Tracker:
    """What the computations read: items by id, active links, dates, last change times,
    and each party's name."""

    items: Mapping[UUID, WorkItem]
    links: tuple[WorkLink, ...]
    dates: Mapping[UUID, Mapping[DateKind, ItemDate]]
    last_changed: Mapping[UUID, datetime]
    party_names: Mapping[UUID, str]

    def children(self, item_id: UUID) -> list[WorkItem]:
        return children(item_id, self.items.values())

    def descendants(self, item_id: UUID) -> list[WorkItem]:
        return descendants(item_id, self.items.values())

    def date_of(self, item_id: UUID, kind: DateKind) -> date | None:
        found = self.dates.get(item_id, {}).get(kind)
        return found.value if found else None

    def ask(self, item: WorkItem, today: date) -> str | None:
        """The item's ask in words (``ask_text``); None when it waits on no one."""
        if item.waiting_on_party_id is None or item.asked_on is None:
            return None
        party = self.party_names.get(item.waiting_on_party_id, "a party")
        return ask_text(party, item.asked_on, today)


@define(frozen=True, slots=True)
class ItemStatusView:
    state: ItemState
    flags: tuple[Flag, ...] = ()
    # The flags in words: what passed, and the next step.
    note: str | None = None
    health: Health | None = None
    forecast: date | None = None
    undated: int = 0
    decide_by: date | None = None
    # The earliest the item can start: the latest finish among what blocks it or
    # anything above it (a blocking project's forecast finish when it has one).
    starts_after: date | None = None


def _resolved(tracker: Tracker, blocker_id: UUID) -> bool:
    blocker = tracker.items.get(survivor(blocker_id, tracker.items))
    return blocker is None or blocker.is_resolved


def unresolved_blockers(tracker: Tracker, item: WorkItem) -> list[UUID]:
    """Blockers on the item or on anything above it that still block."""
    chain = {item.id, *(a.id for a in ancestors(item, tracker.items))}
    return [
        link.blocker_id
        for link in tracker.links
        if link.is_active
        and link.item_id in chain
        and not _resolved(tracker, link.blocker_id)
    ]


def _inactive(tracker: Tracker, item: WorkItem) -> bool:
    return any(
        a.type == "option" and a.status in {"open", "dropped"}
        for a in ancestors(item, tracker.items)
    )


def _firm_due_passed(item: WorkItem, today: date) -> bool:
    return item.firm_due is not None and item.firm_due < today


def _finish_passed(tracker: Tracker, item: WorkItem, today: date) -> bool:
    finish = tracker.date_of(item.id, "finish")
    return finish is not None and finish < today


def _is_late(tracker: Tracker, item: WorkItem, today: date) -> bool:
    return _firm_due_passed(item, today) or _finish_passed(tracker, item, today)


def task_state(  # ruff: ignore[too-many-return-statements] (one per state)
    tracker: Tracker, item: WorkItem, today: date
) -> ItemState:
    """The task's (or option's) state: the first that is true of it, in the order the
    module's docstring gives."""
    if item.status in {"done", "dropped", "merged", "proposed"}:
        return item.status
    if item.type == "option" and item.status == "decided":
        return "decided"
    if _inactive(tracker, item) or (item.type == "option" and item.status == "open"):
        return "inactive"
    if _firm_due_passed(item, today):
        return "late"
    if item.status == "on_hold":
        return "on_hold"
    if unresolved_blockers(tracker, item):
        return "blocked"
    if _finish_passed(tracker, item, today):
        return "late"
    if item.waiting_on_party_id is not None:
        return "waiting"
    started = tracker.date_of(item.id, "started")
    if started is not None and started <= today:
        return "underway"
    return "ready"


def _passed(
    tracker: Tracker, item: WorkItem, state: ItemState, today: date
) -> ItemDate | None:
    """The first planned date that passed and was not confirmed since. A start date
    stops counting once the work started."""
    started = state == "underway" or tracker.date_of(item.id, "started") is not None
    for kind in _PLANNED:
        found = tracker.dates.get(item.id, {}).get(kind)
        if found is None or found.value is None or (kind == "start" and started):
            continue
        confirmed = found.confirmed_on is not None and found.confirmed_on >= found.value
        if found.value < today and not confirmed:
            return found
    return None


def _flags(
    tracker: Tracker, item: WorkItem, state: ItemState, now: datetime
) -> list[tuple[Flag, str]]:
    """Each flag on the item with its words."""
    today = now.date()
    flags: list[tuple[Flag, str]] = []
    if _inactive(tracker, item) and (
        item.status == "done" or tracker.date_of(item.id, "started") is not None
    ):
        flags.append((
            "started_unchosen",
            "Work started under an option not chosen. Drop it, or reopen the choice?",
        ))
    if item.is_closed:
        return flags
    if (
        item.firm_due is not None
        and _firm_due_passed(item, today)
        and not item.is_resolved
    ):
        flags.append((
            "firm_due_passed",
            f"Firm due {day_text(item.firm_due, today)} passed. Done, or what now?",
        ))
    last = tracker.last_changed.get(item.id)
    if state == "underway" and (last is None or now - last >= NO_NEWS_AFTER):
        since = (
            f"since {day_text(last.astimezone(now.tzinfo).date(), today)}"
            if last
            else "recorded"
        )
        flags.append(("no_news", f"No news {since}. Still underway?"))
    passed = _passed(tracker, item, state, today)
    if passed is not None and passed.value is not None:
        flags.append((
            "not_confirmed",
            f"{_PLANNED[passed.kind]} date {day_text(passed.value, today)} passed. "
            "Still on? New date?",
        ))
    ask = tracker.ask(item, today)
    if ask is not None and item.asked_on is not None:
        if item.expect_by is not None and item.expect_by < today:
            flags.append((
                "waiting_overdue",
                f"{ask}. Expected by {day_text(item.expect_by, today)}, not in yet: "
                "ask again?",
            ))
        elif (
            item.expect_by is None and item.asked_on + WAITING_RESURFACES_AFTER <= today
        ):
            flags.append(("waiting_overdue", f"{ask}. No answer yet: ask again?"))
    return flags


def _flagged(
    tracker: Tracker, item: WorkItem, view: ItemStatusView, now: datetime
) -> ItemStatusView:
    """The view with the item's flags and their words."""
    flags = _flags(tracker, item, view.state, now)
    return evolve(
        view,
        flags=tuple(f for f, _ in flags),
        note=" ".join(words for _, words in flags) or None,
    )


def decide_by(tracker: Tracker, decision: WorkItem) -> date | None:
    """The decision's one date: its own target or firm due, or the earliest date
    something after it needs it."""
    candidates = [d for d in (decision.target, decision.firm_due) if d is not None]
    blocked = [
        tracker.items[link.item_id]
        for link in tracker.links
        if link.is_active
        and link.blocker_id == decision.id
        and link.item_id in tracker.items
    ]
    turned_on = [
        d
        for option in tracker.children(decision.id)
        for d in tracker.descendants(option.id)
    ]
    for work in [*blocked, *turned_on]:
        needed = tracker.date_of(work.id, "start") or work.firm_due
        if needed is not None:
            candidates.append(needed - timedelta(days=work.lead_time_days or 0))
    return min(candidates) if candidates else None


def tasks_waiting_on(tracker: Tracker, item_id: UUID) -> int:
    """How many unfinished tasks wait on the item: those under it, and those it blocks
    with everything under them."""
    blocked = {link.item_id for link in tracker.links if link.blocker_id == item_id}
    waiting = blocked | {
        i.id for root in (item_id, *blocked) for i in tracker.descendants(root)
    }
    return sum(
        1
        for i in waiting
        if (task := tracker.items.get(i)) is not None
        and task.type == "task"
        and task.status in UNFINISHED_STATUSES
    )


def _has_open_work(tracker: Tracker, project: WorkItem) -> bool:
    """Whether anything open or on hold is live under the project.

    Settled records (decided, final, done, dropped, merged), an option not chosen, and
    anything under an option pending or not chosen do not count.
    """
    return any(
        i.status in UNFINISHED_STATUSES
        and not (i.type == "option" and i.status == "open")
        and not _inactive(tracker, i)
        for i in tracker.descendants(project.id)
    )


def project_view(tracker: Tracker, project: WorkItem, today: date) -> ItemStatusView:
    under = [i for i in tracker.descendants(project.id) if i.type == "task"]
    open_tasks = [
        t
        for t in under
        if not t.is_closed and t.status != "proposed" and not _inactive(tracker, t)
    ]
    finishes = [tracker.date_of(t.id, "finish") for t in open_tasks]
    undated = sum(1 for f in finishes if f is None)
    dated = [f for f in finishes if f is not None]
    forecast = max(dated) if dated else None
    if project.status in {"done", "dropped", "merged", "proposed", "on_hold"}:
        state: ItemState = project.status
    elif any(t.status == "done" or tracker.date_of(t.id, "started") for t in under):
        state = "underway"
    else:
        state = "not_started"
    if project.is_closed:
        health: Health | None = None
    elif _is_late(tracker, project, today) or any(
        _is_late(tracker, t, today) for t in open_tasks
    ):
        health = "late"
    elif undated or (forecast is None and _has_open_work(tracker, project)):
        # Open work with no finish date anywhere under it: no forecast to judge by.
        health = "not_known"
    elif (
        project.target is not None
        and forecast is not None
        and forecast > project.target
    ):
        health = "at_risk"
    else:
        health = "on_track"
    return ItemStatusView(
        state=state, health=health, forecast=forecast, undated=undated
    )


def _finish_of(tracker: Tracker, blocker: WorkItem, today: date) -> date | None:
    if blocker.type == "project":
        return project_view(tracker, blocker, today).forecast
    return tracker.date_of(blocker.id, "finish")


def starts_after(tracker: Tracker, item: WorkItem, today: date) -> date | None:
    """The latest known finish among the unresolved blockers on the item or above it."""
    finishes = [
        f
        for b in unresolved_blockers(tracker, item)
        if b in tracker.items
        and (f := _finish_of(tracker, tracker.items[b], today)) is not None
    ]
    return max(finishes) if finishes else None


def item_view(tracker: Tracker, item: WorkItem, now: datetime) -> ItemStatusView:
    today = now.date()
    if item.type == "project":
        view = project_view(tracker, item, today)
    elif item.type == "decision":
        state: ItemState = item.status
        if item.status == "open" and _firm_due_passed(item, today):
            state = "late"
        elif item.status == "open" and unresolved_blockers(tracker, item):
            state = "blocked"
        view = ItemStatusView(
            state=state,
            decide_by=decide_by(tracker, item) if not item.is_closed else None,
        )
    else:
        view = ItemStatusView(
            state=task_state(tracker, item, today),
            starts_after=starts_after(tracker, item, today),
        )
    return _flagged(tracker, item, view, now)


def all_views(tracker: Tracker, now: datetime) -> dict[UUID, ItemStatusView]:
    return {
        item_id: item_view(tracker, item, now)
        for item_id, item in tracker.items.items()
    }


def build_tracker(
    items: Iterable[WorkItem],
    links: Iterable[WorkLink],
    dates: Iterable[ItemDate],
    last_changed: Mapping[UUID, datetime],
    parties: Iterable[Party] = (),
) -> Tracker:
    by_item: dict[UUID, dict[DateKind, ItemDate]] = {}
    for d in dates:
        by_item.setdefault(d.item_id, {})[d.kind] = d
    return Tracker(
        items={i.id: i for i in items},
        links=tuple(link for link in links if link.is_active),
        dates=by_item,
        last_changed=last_changed,
        party_names={p.id: p.name for p in parties},
    )


def areas(
    tracker: Tracker, item_places: Mapping[UUID, Iterable[str | None]]
) -> dict[UUID, str | None]:
    """Each item's area: its own; else the one area its places lie in; else its parent's.

    ``item_places`` gives, per item, the area keys of the places it is at.
    """
    found: dict[UUID, str | None] = {}

    def area_of(item: WorkItem, seen: frozenset[UUID]) -> str | None:
        if item.id in found:
            return found[item.id]
        if item.area_key is not None:
            return item.area_key
        place_areas = {a for a in item_places.get(item.id, ()) if a}
        if len(place_areas) == 1:
            return next(iter(place_areas))
        parent = tracker.items.get(item.parent_id) if item.parent_id else None
        if parent is None or parent.id in seen:
            return None
        return area_of(parent, seen | {item.id})

    for item in tracker.items.values():
        found[item.id] = area_of(item, frozenset())
    return found
