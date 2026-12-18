"""The Agent changes list (``/home/review``): agents' writes, one page at a time.

A row is one agent write (``by_write``), worded as the review words it
(``review_words``). On your items holds the applied writes the reader reviews
(``reviews_agent_write``); All holds every agent write: applied, undone, or held
before writes applied at once. A row offers Undo when the reader reviews it and
nothing it set changed since; else it says why not: Changed since, Added (a party,
place, or phase is never removed), Undone, or whose it is to undo.

The log of agent changes is long, so a page reads only its own writes: the write
times from the cursor on, a chunk at a time, until the page is full, then the writes
past each edge that share an agent run (``agent_runs``), so a run that folds is whole.
Group counts and filter options cover the page; a view's count and the total are not
given.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime
from typing import Final
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases._shared.home_writes import ITEM
from src.application.use_cases.home.cells import initials
from src.application.use_cases.home.first_view import dotted, run_line
from src.application.use_cases.home.history import (
    LogWords,
    ReviewedWrite,
    day_of,
    given_reason,
    log_words,
    review_words,
)
from src.application.use_cases.home.lists import DASH
from src.application.use_cases.home.table import (
    Action,
    Avatar,
    Cell,
    Empty,
    Filter,
    Group,
    GroupBy,
    Link,
    ListParams,
    ListRead,
    ListSpec,
    Option,
    Row,
    Sort,
    View,
    col,
    folded,
    matching,
    run_list,
    ungrouped,
)
from src.application.use_cases.home.undo import (
    AgentWrite,
    agent_write,
    in_field_order,
    reviews_agent_write,
)
from src.application.use_cases.home.undo_records import (
    ON_ITEM,
    RECORDS,
    RecordsNow,
    adds_record,
)
from src.domain.entities.home import Change, Item, by_write, makes_record, owner_of
from src.domain.exceptions import ValidationError
from src.domain.home_runs import RUN_GAP, AgentRun, agent_runs, folded_runs
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

AGENT: Final = "agent"
# Write times read at once while a page fills.
_CHUNK: Final = 200
_COLUMNS: Final = (
    col("title", "Record", "title", None, 280),
    col("what", "What changed", "text", 240, 180),
    col("now", "Now", "text", 140, 100),
    col("who", "By", "who", 150, 120, 3),
    col("source", "Source", "text", 180, 120, 1),
    col("why", "Why", "text", 240, 160, 2),
    col("when", "When", "date", 92, 80, 4),
    col("actions", "", "actions", 140, 140, align="end"),
)
_RECORD_KINDS: Final = {
    "party": ("people", "People and firms"),
    "place": ("places", "Places"),
    "phase": ("phases", "Phases"),
}
_ITEMS: Final = ("items", "Items")
_REVIEWED: Final = frozenset({ITEM, *ON_ITEM, *RECORDS})
_STATES: Final = {
    "applied": "Applied",
    "undone": "Undone",
    "settled": "Held, then settled",
    "withdrawn": "Held, then withdrawn",
}
_ANY_AGENT: Final = "An agent"


@define(frozen=True, slots=True)
class Entry:
    """An agent write, whether the reader reviews it, and what it did in words."""

    write: tuple[Change, ...]
    mine: bool
    words: str

    @property
    def first(self) -> Change:
        return self.write[0]


@define(frozen=True, slots=True)
class _Cursor:
    """Where a page starts: after the write time ``at``, less the ``skip`` writes at
    that time already shown. Written as ``<time>~<skip>``."""

    newest_first: bool
    at: datetime | None = None
    skip: int = 0

    @classmethod
    def parse(cls, text: str | None, newest_first: bool) -> _Cursor:
        if text is None:
            return cls(newest_first)
        at, _, skip = text.rpartition("~")
        try:
            found = cls(newest_first, datetime.fromisoformat(at), int(skip))
        except ValueError:
            raise ValidationError(f"No cursor {text!r}") from None
        if found.at is None or found.at.tzinfo is None:
            raise ValidationError(f"A cursor's time names its offset: {text!r}")
        return found

    def past(self, kept: Iterable[Entry]) -> list[Entry]:
        """The kept writes from the cursor on: those at its time less the ``skip``
        shown, as ``after`` counts them."""
        found: list[Entry] = []
        seen = 0
        for e in kept:
            at = e.first.at
            if self.at is not None and (
                at > self.at if self.newest_first else at < self.at
            ):
                continue
            if at == self.at:
                seen += 1
                if seen <= self.skip:
                    continue
            found.append(e)
        return found

    def after(self, page: Sequence[Entry]) -> str:
        """The cursor of the page after ``page``."""
        last = page[-1].first.at
        shown = sum(1 for e in page if e.first.at == last)
        return f"{last.isoformat()}~{shown + (self.skip if last == self.at else 0)}"


@define
class _Window:
    """The agent changes read for a page, by id."""

    uow: UnitOfWorkProtocol
    newest_first: bool
    changes: dict[UUID, Change] = field(factory=dict[UUID, Change])
    # The farthest write time read so far.
    read_to: datetime | None = None

    async def _between(self, one: datetime, other: datetime) -> bool:
        """Read the changes between two times; whether any was new."""
        start, end = sorted((one, other))
        found = await self.uow.changes.list_by_actor_between(AGENT, start, end)
        fresh = [c for c in found if c.id not in self.changes]
        self.changes.update((c.id, c) for c in fresh)
        return bool(fresh)

    async def read_on(self, bound: datetime | None) -> datetime | None:
        """Read the next chunk of write times from ``bound`` on, with all their
        changes; a time already read is not read again. The farthest time read, or
        None once the log ran out."""
        times = await self.uow.changes.change_times(
            AGENT, bound, _CHUNK, newest_first=self.newest_first
        )
        fresh = [t for t in times if t != self.read_to]
        if not fresh:
            return None
        await self._between(fresh[0], fresh[-1])
        self.read_to = fresh[-1]
        return fresh[-1] if len(times) == _CHUNK else None

    def _edge(self, far: bool) -> datetime:
        times = [c.at for c in self.changes.values()]
        return max(times) if far != self.newest_first else min(times)

    async def run_edges(self, cursor_at: datetime | None) -> None:
        """Read past the far edge, and past the cursor, while an agent change lies
        within ``RUN_GAP``, so every run that reaches the page is whole."""
        if not self.changes:
            return
        step = -RUN_GAP if self.newest_first else RUN_GAP
        while await self._between(self._edge(far=True), self._edge(far=True) + step):
            pass
        if cursor_at is not None:
            while await self._between(
                self._edge(far=False), self._edge(far=False) - step
            ):
                pass

    def writes(self) -> list[tuple[Change, ...]]:
        """The writes read to items, their dates, blockers, and places, and to
        parties, places, and phases, in the page's order. A capture's own change
        shows with the item it filed."""
        ordered = sorted(
            (c for c in self.changes.values() if c.record_kind in _REVIEWED),
            key=lambda c: (c.at, str(c.record_id), str(c.id)),
            reverse=self.newest_first,
        )
        return by_write(ordered)


def _record(
    words: LogWords, items: Mapping[UUID, Item], change: Change
) -> tuple[str, Link | None]:
    """The record a write changed, by name, and its link: an item's own dates,
    blockers, and places open the item."""
    name = words.names.get(str(change.record_id), "A record now gone")
    if change.record_kind == ITEM or change.record_kind in ON_ITEM:
        item = items.get(change.record_id)
        return name, Link(item.type, item.id) if item else None
    if change.record_kind == "party":
        return name, Link("party", change.record_id)
    if change.record_kind == "place":
        return name, Link("place", change.record_id)
    if change.record_kind == "phase":
        return name, Link("phase", change.record_id)
    return name, None


def _state_option(entry: Entry) -> Option:
    first = entry.first
    if first.state == "applied" and (
        makes_record(entry.write) or adds_record(entry.write)
    ):
        return Option("added", "Added")
    return Option(first.state, _STATES[first.state])


def undo_cell(
    words: LogWords,
    entry: Entry,
    reviewed: ReviewedWrite | None,
    items: Mapping[UUID, Item],
) -> Cell:
    """Undo, or why not."""
    first = entry.first
    if first.state != "applied":
        return Cell(text=_STATES[first.state], tone="muted")
    if reviewed is None:
        return Cell()
    if not reviewed.write.undoable:
        return Cell(
            text="Added",
            tone="muted",
            title="A record is never removed. Change it in its panel.",
        )
    if reviewed.write.moved:
        return Cell(text="Changed since", tone="warning")
    if not entry.mine:
        item = items.get(first.record_id)
        owner = owner_of(item, items) if item else None
        return Cell(
            text=f"{words.person(owner) or 'The other'}'s to undo", tone="muted"
        )
    return Cell(actions=(Action(key="undo", label="Undo", target_id=first.id),))


def _clock(words: LogWords, at: datetime) -> str:
    """A time of day, "9:12", in the household's time zone."""
    local = at.astimezone(words.now.tzinfo)
    return f"{local.hour}:{local.minute:02d}"


def _at(words: LogWords, at: datetime) -> str:
    """A time in words, "Dec 7, 9:12"."""
    return f"{day_of(at, words.now)}, {_clock(words, at)}"


def _run_meta(words: LogWords, run: AgentRun) -> str:
    times = sorted(w[0].at for w in run.writes)
    last = times[-1].astimezone(words.now.tzinfo)
    span = (
        f"{_at(words, times[0])}{DASH}{_clock(words, last)}" if len(times) > 1 else ""
    )
    return dotted(words.author(run.writes[0][0]), span or _at(words, times[0]))


def when_groups(
    words: LogWords, entries: Sequence[Entry], changes: Iterable[Change]
) -> dict[UUID, Group]:
    """Each write's group by when: a run of ``FOLD_AT`` writes or more is a group of
    its own, labelled by its line and folded; any other write is in its day's."""
    runs = folded_runs([e.write for e in entries], agent_runs(changes))
    in_run = {cid: run for run in runs for cid in run.change_ids}
    found: dict[UUID, Group] = {}
    for entry in entries:
        run = in_run.get(entry.first.id)
        if run is not None:
            found[entry.first.id] = Group(
                key=f"run:{run.key.token_name}:{run.key.start.isoformat()}",
                label=run_line(run),
                color="warning",
                meta=_run_meta(words, run),
                folded=True,
            )
            continue
        day = entry.first.at.astimezone(words.now.tzinfo).date()
        days = (words.now.date() - day).days
        found[entry.first.id] = Group(
            key=f"day:{day.isoformat()}",
            label={0: "Today", 1: "Yesterday"}.get(days, day_of(day, words.now)),
        )
    return found


def _named_groups(keys: set[str]) -> list[Group]:
    return [Group(key=k, label=k) for k in sorted(keys, key=str.casefold)]


def review_spec(
    words: LogWords,
    items: Mapping[UUID, Item],
    reviewed: Mapping[UUID, ReviewedWrite],
    when: Mapping[UUID, Group],
) -> ListSpec[Entry]:
    """Agent changes over the writes read. ``reviewed`` holds the page's writes in
    words, with what each set that changed since; ``when`` each write's group by
    when."""

    def name_of(entry: Entry) -> str:
        return _record(words, items, entry.first)[0]

    def row(entry: Entry, group: str) -> Row:
        first = entry.first
        name, link = _record(words, items, first)
        said = reviewed.get(first.id)
        token = first.token_name or _ANY_AGENT
        moved = said.moved if said else ()
        return Row(
            id=first.id,
            type="change",
            link=link,
            group_key=group,
            cells={
                "title": Cell(text=name, title=name, link=link),
                "what": Cell(text=entry.words, title=entry.words),
                "now": Cell(
                    text=dotted(*(m.current_value for m in moved)), tone="warning"
                )
                if moved
                else Cell(),
                "who": Cell(
                    text=first.author(None),
                    value=first.token_name,
                    avatar=Avatar(initials(token), "agent"),
                ),
                "source": Cell(text=first.source, title=first.source),
                "why": Cell(text=given_reason(first.why), title=first.why),
                "when": Cell(
                    text=day_of(first.at, words.now),
                    value=first.at.isoformat(),
                    title=_at(words, first.at),
                ),
                "actions": undo_cell(words, entry, said, items),
            },
            meta=dotted(entry.words, day_of(first.at, words.now)),
        )

    def view(key: str, label: str, mine: bool, empty: Empty) -> View[Entry]:
        return View(
            key=key,
            label=label,
            holds=(lambda e: e.mine) if mine else (lambda _e: True),
            sort="newest",
            group="when",
            columns=_COLUMNS,
            empty=empty,
        )

    return ListSpec(
        kind="review",
        views=(
            view(
                "mine",
                "On your items",
                True,
                Empty(
                    title="No agent has changed your items.",
                    hint="Agents' changes apply at once and show here, each with an "
                    "Undo.",
                ),
            ),
            view(
                "all",
                "All",
                False,
                Empty(
                    title="No agent has made a change yet.",
                    hint="Give an agent a token in Settings, and its changes show here.",
                ),
            ),
        ),
        sorts=(
            Sort(
                key="newest",
                label="Newest first",
                direction="descending",
                value=lambda e: e.first.at,
            ),
            Sort(
                key="oldest",
                label="Oldest first",
                direction="ascending",
                value=lambda e: e.first.at,
            ),
        ),
        group_bys=(
            GroupBy(
                key="when",
                label="When",
                of=lambda e: when[e.first.id].key,
                groups=lambda keys: list(
                    {g.key: g for g in when.values() if g.key in keys}.values()
                ),
            ),
            GroupBy(
                key="who",
                label="Agent",
                of=lambda e: e.first.token_name or _ANY_AGENT,
                groups=_named_groups,
            ),
            GroupBy(key="record", label="Record", of=name_of, groups=_named_groups),
            ungrouped("Agent changes"),
        ),
        filters=(
            Filter(
                key="who",
                label="Agent",
                values=lambda e: [Option(t, t)] if (t := e.first.token_name) else [],
            ),
            Filter(
                key="record_kind",
                label="Record",
                values=lambda e: [
                    Option(*_RECORD_KINDS.get(e.first.record_kind, _ITEMS))
                ],
            ),
            Filter(key="state", label="State", values=lambda e: [_state_option(e)]),
        ),
        row=row,
        search=lambda e: folded(
            name_of(e), e.words, e.first.token_name, e.first.source, e.first.why
        ),
        searched=Empty(
            title='No change matches "{q}".',
            hint="Search looks at the record, what changed, the agent, the source and "
            "the why.",
        ),
    )


def entry_of(
    reader: UUID, words: LogWords, items: Mapping[UUID, Item], write: tuple[Change, ...]
) -> Entry:
    if write[0].record_kind == ITEM:
        write = in_field_order(write)
    made = makes_record(write) or adds_record(write)
    plain = review_words(words, AgentWrite(write, made, ())).words
    mine = write[0].state == "applied" and reviews_agent_write(reader, write, items)
    return Entry(write, mine, plain)


async def review_list(
    uow: UnitOfWorkProtocol, reader: UUID, params: ListParams
) -> ListRead:
    """One page of agent changes for the reader, by the rule in the module's
    docstring."""
    cursor = _Cursor.parse(params.cursor, (params.sort or "newest") != "oldest")
    items = {i.id: i for i in await uow.items.list_all()}
    words = await log_words(uow, list(items.values()))
    probe = review_spec(words, items, {}, {})
    window = _Window(uow, cursor.newest_first)

    def shown() -> tuple[list[Entry], list[Entry]]:
        """Every write read, and those of the page on that the request keeps."""
        entries = [entry_of(reader, words, items, w) for w in window.writes()]
        return entries, cursor.past(matching(probe, entries, params))

    bound = cursor.at
    while (bound := await window.read_on(bound)) is not None:
        if len(shown()[1]) > params.limit:
            break
    await window.run_edges(cursor.at)
    entries, kept = shown()
    page = kept[: params.limit]
    now = RecordsNow(uow, batch=True)
    reviewed = {
        e.first.id: review_words(words, await agent_write(uow, e.write, items, now))
        for e in page
        if e.first.state == "applied"
    }
    in_view = matching(probe, entries, evolve(params, q=None, filters=()))
    spec = review_spec(
        words, items, reviewed, when_groups(words, in_view, window.changes.values())
    )
    read = run_list(spec, page, evolve(params, cursor=None, limit=max(len(page), 1)))
    return evolve(
        read,
        total=None,
        next_cursor=cursor.after(page) if len(kept) > params.limit else None,
        controls=evolve(
            read.controls,
            views=tuple(evolve(v, count=None) for v in read.controls.views),
        ),
    )
