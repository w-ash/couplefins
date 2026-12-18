"""The tables of records that are not items: People and firms, Places, and Captures.

- People and firms. All. Waiting on: parties an open item waits on. With open work:
  parties that do an open item, or that one waits on.
- Places. All. With open work: places with an open item at them, or at a place
  inside them.
- Captures. To file: open captures of both people. Filed. Dismissed. A Filed or
  Dismissed one a person handled offers Undo of that change while it stands.

Open work is work not resolved and past Proposed (``UNFINISHED_STATUSES``).
"""

from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING, Final
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases.home.cells import (
    PARTY_KINDS,
    Sheet,
    initials,
    party_cell,
    some_names,
)
from src.application.use_cases.home.first_view import count_of, one_line
from src.application.use_cases.home.lists import person_groups
from src.application.use_cases.home.table import (
    Action,
    Avatar,
    Cell,
    Direction,
    Empty,
    Filter,
    Group,
    GroupBy,
    Link,
    ListSpec,
    Option,
    Row,
    Sort,
    View,
    col,
    folded,
    ungrouped,
)
from src.domain.entities.home import (
    UNFINISHED_STATUSES,
    Capture,
    Change,
    Item,
    Party,
    PartyKind,
    Place,
)
from src.domain.home_status import day_text

if TYPE_CHECKING:
    from _typeshed import SupportsRichComparison

# Each party kind as a group heading, and the Add row's words for one.
_KIND_GROUPS: Final[Mapping[PartyKind, tuple[str, str]]] = {
    "person": ("People", "Add a person"),
    "firm": ("Firms", "Add a firm"),
    "agency": ("Agencies", "Add an agency"),
    "group": ("Groups", "Add a group"),
    "agent": ("Agents", "Add an agent"),
    "other": ("Other", "Add another party"),
}


def sort[T](
    key: str,
    label: str,
    value: Callable[[T], SupportsRichComparison | None],
    direction: Direction = "ascending",
    *,
    only_in_views: bool = False,
) -> Sort[T]:
    return Sort(
        key=key,
        label=label,
        direction=direction,
        value=value,
        only_in_views=only_in_views,
    )


def names_cell(names: Iterable[str]) -> Cell:
    """Names, the first few in full and a count of the rest; all of them in
    ``title``."""
    found = sorted(set(names), key=str.casefold)
    return Cell(text=some_names(found), title=", ".join(found) or None)


def _open_work(read_items: Iterable[Item]) -> list[Item]:
    return [
        i for i in read_items if i.status in UNFINISHED_STATUSES and i.type != "option"
    ]


# -- People and firms -------------------------------------------------------------


@define(frozen=True, slots=True)
class PartyWork:
    """A party with the open items it does and the open items that wait on it."""

    party: Party
    does: list[Item] = field(factory=list[Item])
    waited: list[Item] = field(factory=list[Item])

    @property
    def open_work(self) -> list[Item]:
        seen = {i.id: i for i in (*self.does, *self.waited)}
        return list(seen.values())


def party_work(s: Sheet) -> list[PartyWork]:
    """Every party, by name, with its open work, in outline order."""
    found = {p.id: PartyWork(p) for p in s.read.parties.values()}
    for item in sorted(
        _open_work(s.read.items.values()), key=lambda i: s.order.get(i.id, 0)
    ):
        doer = found.get(item.doer_party_id) if item.doer_party_id else None
        if doer is not None:
            doer.does.append(item)
        waited = (
            found.get(item.waiting_on_party_id) if item.waiting_on_party_id else None
        )
        if waited is not None:
            waited.waited.append(item)
    return sorted(found.values(), key=lambda w: w.party.name.casefold())


_PARTY_A: Final = (
    col("title", "Name", "title", None, 280),
    col("kind", "Kind", "text", 96, 80, 4),
    col("trade", "Trade", "text", 160, 120, 3),
    col("open_work", "Open work", "count", 96, 80, align="end"),
    col("waits", "We wait on them for", "link", 240, 160, 2),
    col("projects", "Projects", "text", 240, 160, 1),
    col("reach_by", "Reach them through", "link", 180, 120, 5, hidden=True),
    col("member_of", "Part of", "link", 160, 120, 6, hidden=True),
    col("referred_by", "Referred by", "link", 160, 120, 7, hidden=True),
    col("license", "License", "text", 160, 120, 8, hidden=True),
)
_WAITING_RANKS: Final = {"projects": 1, "trade": 2, "kind": 3}
_PARTY_B: Final = tuple(
    evolve(c, drop_rank=_WAITING_RANKS.get(c.key, c.drop_rank)) for c in _PARTY_A
)


def _longest_waited(work: PartyWork) -> Item | None:
    """The open item that has waited on the party longest: the first asked."""
    return min(work.waited, key=lambda i: i.asked_on or date.max, default=None)


def _first_asked(work: PartyWork) -> date | None:
    waited = _longest_waited(work)
    return waited.asked_on if waited else None


def party_row(s: Sheet, work: PartyWork, group: str) -> Row:
    party = work.party
    waited = _longest_waited(work)
    late = waited is not None and s.read.views[waited.id].state == "late"
    asked = waited.asked_on if waited else None
    n = len(work.open_work)
    projects = [p.title for i in work.open_work if (p := s.project(i)) is not None]
    return Row(
        id=party.id,
        type="party",
        link=Link("party", party.id),
        group_key=group,
        cells={
            "title": Cell(
                text=party.name,
                value=party.name,
                title=party.name,
                avatar=s.party_avatar(party),
                detail=", ".join(party.other_names) or None,
                link=Link("party", party.id),
            ),
            "kind": Cell(text=PARTY_KINDS[party.kind], value=party.kind),
            "trade": Cell(text=party.trade, value=party.trade),
            "open_work": Cell(text=str(n) if n else None, value=n),
            "waits": Cell(
                text=waited.title,
                value=str(waited.id),
                title=waited.title,
                link=s.link(waited),
                tone="destructive" if late else None,
                detail=f"asked {day_text(asked, s.today)}" if asked else None,
            )
            if waited
            else Cell(),
            "projects": names_cell(projects),
            "reach_by": party_cell(s, party.reach_by_id),
            "member_of": party_cell(s, party.member_of_id),
            "referred_by": party_cell(s, party.referred_by_id),
            "license": Cell(text=party.license, value=party.license),
        },
        meta=" · ".join(x for x in (PARTY_KINDS[party.kind], party.trade) if x),
    )


def party_spec(s: Sheet) -> ListSpec[PartyWork]:
    def project_options(w: PartyWork) -> list[Option]:
        found = {p.id: p for i in w.open_work if (p := s.project(i)) is not None}
        return [Option(str(p.id), p.title) for p in found.values()]

    sorts: tuple[Sort[PartyWork], ...] = (
        sort("title", "Name", lambda w: w.party.name.casefold()),
        sort("open_work", "Open work", lambda w: len(w.open_work), "descending"),
        sort("asked", "Asked", _first_asked, only_in_views=True),
        sort("kind", "Kind", lambda w: list(PARTY_KINDS).index(w.party.kind)),
        sort(
            "trade",
            "Trade",
            lambda w: w.party.trade.casefold() if w.party.trade else None,
        ),
    )
    every = tuple(x.key for x in sorts if not x.only_in_views)
    views: tuple[View[PartyWork], ...] = (
        View(
            key="all",
            label="All",
            holds=lambda _w: True,
            sort="title",
            group="kind",
            columns=_PARTY_A,
            empty=Empty(
                title="No people or firms yet.",
                hint="Add a firm when you get a quote, or let an agent add the ones your "
                "email names.",
            ),
        ),
        View(
            key="waiting",
            label="Waiting on",
            holds=lambda w: bool(w.waited),
            sort="asked",
            group="none",
            columns=_PARTY_B,
            empty=Empty(
                title="We wait on no one.",
                hint="A party shows here once a task waits on it.",
            ),
            sorts=(*every, "asked"),
        ),
        View(
            key="working",
            label="With open work",
            holds=lambda w: bool(w.open_work),
            sort="title",
            group="kind",
            columns=_PARTY_A,
            empty=Empty(
                title="No one has open work.",
                hint="Name who does a task, and they show here.",
            ),
        ),
    )
    return ListSpec(
        kind="parties",
        views=views,
        sorts=sorts,
        group_bys=(
            GroupBy(
                key="kind",
                label="Kind",
                of=lambda w: w.party.kind,
                groups=lambda _keys: [
                    Group(key=k, label=label, add_label=add, add_defaults={"kind": k})
                    for k, (label, add) in _KIND_GROUPS.items()
                ],
            ),
            ungrouped("People and firms", "Add a person or firm"),
        ),
        filters=(
            Filter(
                key="kind",
                label="Kind",
                values=lambda w: [Option(w.party.kind, PARTY_KINDS[w.party.kind])],
            ),
            Filter(
                key="trade",
                label="Trade",
                values=lambda w: (
                    [Option(w.party.trade, w.party.trade)] if w.party.trade else []
                ),
            ),
            Filter(key="project", label="Project", values=project_options),
        ),
        row=lambda w, g: party_row(s, w, g),
        search=lambda w: folded(w.party.name, *w.party.other_names, w.party.trade),
        searched=Empty(
            title='No one matches "{q}".',
            hint="Search looks at names, other names and trades.",
        ),
    )


# -- Places -----------------------------------------------------------------------


@define(frozen=True, slots=True)
class PlaceWork:
    """A place with the open items at it or at a place inside it."""

    place: Place
    work: list[Item]


def place_work(s: Sheet) -> list[PlaceWork]:
    """Every place, by name, with the open work at it or inside it."""
    places = s.read.places
    at: dict[UUID, list[Item]] = {}
    for item in _open_work(s.read.items.values()):
        for place in s.places_of.get(item.id, ()):
            seen: set[UUID] = set()
            node: Place | None = place
            while node is not None and node.id not in seen:
                seen.add(node.id)
                at.setdefault(node.id, []).append(item)
                node = places.get(node.part_of_id) if node.part_of_id else None
    return sorted(
        (
            PlaceWork(
                p,
                sorted(
                    {i.id: i for i in at.get(p.id, [])}.values(),
                    key=lambda i: s.order.get(i.id, 0),
                ),
            )
            for p in places.values()
        ),
        key=lambda w: w.place.name.casefold(),
    )


_PLACE_COLUMNS: Final = (
    col("title", "Place", "title", None, 280),
    col("part_of", "Part of", "link", 160, 120, 3),
    col("firms", "Firms working here", "text", 240, 160, 2),
    col("open_work", "Open work", "count", 96, 80, align="end"),
    col("projects", "Projects", "text", 240, 160, 1),
    col("other_names", "Other names", "text", 180, 120, 4, hidden=True),
)
TOP: Final = "top"


def place_row(s: Sheet, work: PlaceWork, group: str) -> Row:
    place = work.place
    parent = s.read.places.get(place.part_of_id) if place.part_of_id else None
    firms = [
        party.name
        for i in work.work
        if i.doer_party_id
        and (party := s.read.parties.get(i.doer_party_id)) is not None
        and party.kind != "person"
    ]
    n = len(work.work)
    return Row(
        id=place.id,
        type="place",
        link=Link("place", place.id),
        group_key=group,
        cells={
            "title": Cell(
                text=place.name,
                value=place.name,
                title=place.name,
                avatar=Avatar(initials(place.name), "firm"),
                link=Link("place", place.id),
            ),
            "part_of": Cell(
                text=parent.name, value=str(parent.id), link=Link("place", parent.id)
            )
            if parent
            else Cell(),
            "firms": names_cell(firms),
            "open_work": Cell(text=str(n) if n else None, value=n),
            "projects": names_cell(
                p.title for i in work.work if (p := s.project(i)) is not None
            ),
            "other_names": Cell(text=", ".join(place.other_names) or None),
        },
        meta=count_of(n, "open item", "open items") if n else None,
    )


def place_spec(s: Sheet, works: Sequence[PlaceWork]) -> ListSpec[PlaceWork]:
    places = s.read.places
    open_at = {w.place.id: len(w.work) for w in works}

    def parent_key(w: PlaceWork) -> str:
        return str(w.place.part_of_id) if w.place.part_of_id else TOP

    def part_of_groups(keys: set[str]) -> list[Group]:
        parents = sorted(
            (places[UUID(k)] for k in keys if k != TOP),
            key=lambda p: p.name.casefold(),
        )
        return [
            Group(key=TOP, label="Not part of another place", add_label="Add a place"),
            *(
                Group(
                    key=str(p.id),
                    label=p.name,
                    meta=f"{open_at[p.id]} open" if open_at.get(p.id) else None,
                    add_label=f"Add a place in {p.name}",
                    add_defaults={"part_of_id": str(p.id)},
                )
                for p in parents
            ),
        ]

    def project_options(w: PlaceWork) -> list[Option]:
        found = {p.id: p for i in w.work if (p := s.project(i)) is not None}
        return [Option(str(p.id), p.title) for p in found.values()]

    def part_of_option(w: PlaceWork) -> list[Option]:
        parent = places.get(w.place.part_of_id) if w.place.part_of_id else None
        if parent is None:
            return [Option(TOP, "Not part of another place")]
        return [Option(str(parent.id), parent.name)]

    sorts: tuple[Sort[PlaceWork], ...] = (
        sort("title", "Name", lambda w: w.place.name.casefold()),
        sort("open_work", "Open work", lambda w: len(w.work), "descending"),
        sort(
            "part_of",
            "Part of",
            lambda w: (
                p.name.casefold()
                if (p := places.get(w.place.part_of_id or w.place.id))
                and w.place.part_of_id
                else None
            ),
        ),
    )
    return ListSpec(
        kind="places",
        views=(
            View(
                key="all",
                label="All",
                holds=lambda _w: True,
                sort="title",
                group="part_of",
                columns=_PLACE_COLUMNS,
                empty=Empty(
                    title="No places yet.",
                    hint="Add the rooms and parts of the house where work happens.",
                ),
            ),
            View(
                key="with_work",
                label="With open work",
                holds=lambda w: bool(w.work),
                sort="title",
                group="part_of",
                columns=_PLACE_COLUMNS,
                empty=Empty(
                    title="No place has open work.",
                    hint="Put a task at a place in its panel, and the place shows here.",
                ),
            ),
        ),
        sorts=sorts,
        group_bys=(
            GroupBy(
                key="part_of", label="Part of", of=parent_key, groups=part_of_groups
            ),
            ungrouped("Places", "Add a place"),
        ),
        filters=(
            Filter(key="part_of", label="Part of", values=part_of_option),
            Filter(key="project", label="Project", values=project_options),
        ),
        row=lambda w, g: place_row(s, w, g),
        search=lambda w: folded(w.place.name, *w.place.other_names),
        searched=Empty(
            title='No place matches "{q}".',
            hint="Search looks at names and other names.",
        ),
    )


# -- Captures ---------------------------------------------------------------------


@define(frozen=True, slots=True)
class Handled:
    """A capture, with the person's change that filed or dismissed it, if any."""

    capture: Capture
    change: Change | None = None


_CAPTURE_A: Final = (
    col("title", "Capture", "title", None, 280),
    col("whose", "Whose", "who", 150, 120, 2),
    col("captured", "Captured", "date", 92, 80, 1),
    col("actions", "", "actions", 168, 168, align="end"),
)
_CAPTURE_B: Final = (
    col("title", "Capture", "title", None, 280),
    col("whose", "Whose", "who", 150, 120, 3),
    col("filed_onto", "Filed onto", "link", 240, 160),
    col("handled", "Filed", "text", 200, 140, 2),
    col("captured", "Captured", "date", 92, 80, 1),
    col("actions", "", "actions", 96, 96, align="end"),
)
_CAPTURE_C: Final = (
    col("title", "Capture", "title", None, 280),
    col("whose", "Whose", "who", 150, 120, 3),
    col("reason", "Reason", "text", 280, 160),
    col("handled", "Dismissed", "text", 200, 140, 2),
    col("captured", "Captured", "date", 92, 80, 1),
    col("actions", "", "actions", 96, 96, align="end"),
)


def capture_actions(h: Handled) -> tuple[Action, ...]:
    """File and Dismiss for an open capture; Undo of the person's filing or dismissal
    while it stands."""
    capture = h.capture
    if capture.is_open:
        return (
            Action(key="file", label="File", target_id=capture.id, primary=True),
            Action(key="dismiss", label="Dismiss", target_id=capture.id),
        )
    if h.change is not None and h.change.actor_kind == "person":
        return (Action(key="undo", label="Undo", target_id=h.change.id),)
    return ()


def capture_row(s: Sheet, h: Handled, group: str) -> Row:
    capture = h.capture
    filed = s.read.items.get(capture.filed_item_id) if capture.filed_item_id else None
    at = capture.captured_at
    return Row(
        id=capture.id,
        type="capture",
        group_key=group,
        cells={
            "title": Cell(
                text=one_line(capture.text), value=capture.text, title=capture.text
            ),
            "whose": Cell(
                text=s.name(capture.person_id),
                value=str(capture.person_id),
                avatar=s.person_avatar(capture.person_id),
            ),
            "captured": Cell(
                text=s.day(at), value=at.isoformat(), title=at.isoformat()
            ),
            "filed_onto": Cell(
                text=filed.title,
                value=str(filed.id),
                title=filed.title,
                link=s.link(filed),
            )
            if filed
            else Cell(),
            "reason": Cell(
                text=capture.dismissed_reason, title=capture.dismissed_reason
            ),
            "handled": Cell(
                text=f"{s.name(h.change.person_id)} · {s.day(h.change.at)}",
                value=h.change.at.isoformat(),
            )
            if h.change
            else Cell(),
            "actions": Cell(actions=capture_actions(h)),
        },
        meta=f"{s.name(capture.person_id)} · {s.day(at)}",
    )


def capture_spec(s: Sheet) -> ListSpec[Handled]:
    reader = s.reader

    def whose_groups(_keys: set[str]) -> list[Group]:
        groups = person_groups(s)
        return [
            Group(
                key=g.key,
                label=g.label,
                meta="From the daily notice",
                folded=g.key != str(reader),
            )
            for g in sorted(groups, key=lambda g: g.key != str(reader))
        ]

    sorts: tuple[Sort[Handled], ...] = (
        sort("newest", "Newest first", lambda h: h.capture.captured_at, "descending"),
        sort("oldest", "Oldest first", lambda h: h.capture.captured_at),
        sort(
            "handled",
            "Filed or dismissed",
            lambda h: h.change.at if h.change else None,
            "descending",
            only_in_views=True,
        ),
    )
    handled_sorts = ("newest", "oldest", "handled")
    return ListSpec(
        kind="captures",
        views=(
            View(
                key="to_file",
                label="To file",
                holds=lambda h: h.capture.is_open,
                sort="newest",
                group="whose",
                columns=_CAPTURE_A,
                empty=Empty(
                    title="Nothing to file.",
                    hint="Thoughts you reply to the daily notice land here, to file as a "
                    "task or dismiss.",
                ),
            ),
            View(
                key="filed",
                label="Filed",
                holds=lambda h: h.capture.filed_item_id is not None,
                sort="handled",
                group="none",
                columns=_CAPTURE_B,
                empty=Empty(
                    title="No capture is filed yet.",
                    hint="File a capture from To file as a new task or onto an item.",
                ),
                sorts=handled_sorts,
            ),
            View(
                key="dismissed",
                label="Dismissed",
                holds=lambda h: h.capture.dismissed_reason is not None,
                sort="handled",
                group="none",
                columns=_CAPTURE_C,
                empty=Empty(title="No capture is dismissed."),
                sorts=handled_sorts,
            ),
        ),
        sorts=sorts,
        group_bys=(
            GroupBy(
                key="whose",
                label="Whose",
                of=lambda h: str(h.capture.person_id),
                groups=whose_groups,
            ),
            ungrouped("Captures"),
        ),
        filters=(
            Filter(
                key="whose",
                label="Whose",
                values=lambda h: [
                    Option(str(h.capture.person_id), s.name(h.capture.person_id))
                ],
            ),
        ),
        row=lambda h, g: capture_row(s, h, g),
        search=lambda h: folded(h.capture.text, h.capture.dismissed_reason),
        searched=Empty(
            title='No capture matches "{q}" in {view}.',
            hint="Check the words, or clear the search.",
        ),
    )
