"""The tables of records that are not items: People and firms, Places, and the Inbox.

- People and firms. All. Waiting on: parties an open item waits on. With work:
  parties that do an open item, or that one waits on.
- Places. All. With work: places with an open item at them, or at a place inside
  them.
- The Inbox page (captures). To file: open captures of both people. Filed. Dismissed. A Filed or
  Dismissed one a person handled offers Undo of that change while it stands.

Open work is work not resolved and past Proposed (``UNFINISHED_STATUSES``).
"""

from collections.abc import Iterable, Mapping
from datetime import date
from typing import Final
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases.home.cells import (
    NO_ONE,
    NONE,
    PARTY_KINDS,
    Sheet,
    at_cell,
    by_name,
    choices_of,
    count_cell,
    initials,
    item_cell,
    menu,
    party_cell,
    person_cell,
    search_picker,
    some_names,
    text_picker,
)
from src.application.use_cases.home.first_view import count_of, dotted, one_line
from src.application.use_cases.home.lists import TITLE_MIN, person_groups, who_col
from src.application.use_cases.home.table import (
    Action,
    Add,
    Ask,
    Avatar,
    Cell,
    Choice,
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
    Write,
    WriteRoute,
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

# What parts the other names of a party or a place: a firm's name can hold a comma
# ("Oak Fencing, Inc.").
_NAME_BREAK: Final = ";"
# The label of a party's or a place's name.
NAME: Final = "Name"
# Each party kind as a group heading, and the Add row's words for one.
_KIND_GROUPS: Final[Mapping[PartyKind, tuple[str, str]]] = {
    "person": ("People", "Add person"),
    "firm": ("Firms", "Add firm"),
    "agency": ("Agencies", "Add agency"),
    "group": ("Groups", "Add group"),
    "agent": ("Agents", "Add agent"),
    "other": ("Other", "Add other"),
}


def other_names_cell(names: Iterable[str], route: WriteRoute) -> Cell:
    """Other names as they are typed, each parted from the next."""
    text = f"{_NAME_BREAK} ".join(names) or None
    picker = text_picker("other_names", route, nullable=True, separator=_NAME_BREAK)
    return Cell(text=text, value=text, picker=picker)


def text_cell(text: str | None, field: str, route: WriteRoute) -> Cell:
    """A text that may be empty, edited as it is."""
    picker = text_picker(field, route, nullable=True)
    return Cell(text=text or None, value=text or None, picker=picker)


def names_cell(names: Iterable[str]) -> Cell:
    """Names, the first few in full and a count of the rest; all of them in
    ``title``."""
    found = sorted(set(names), key=str.casefold)
    return Cell(text=some_names(found), title=", ".join(found) or None)


def open_work(items: Iterable[Item]) -> list[Item]:
    """The open items that are not options."""
    return [i for i in items if i.status in UNFINISHED_STATUSES and i.type != "option"]


def project_options(s: Sheet, items: Iterable[Item]) -> list[Option]:
    """The projects the items are in, as filter options."""
    found = {p.id: p for i in items if (p := s.project(i)) is not None}
    return [Option(str(p.id), p.title) for p in found.values()]


def chain_up[R: (Party, Place)](record: R, up: Mapping[UUID, R]) -> list[R]:
    """The record and what it is part of, nearest first, each once."""
    found: list[R] = []
    seen: set[UUID] = set()
    node: R | None = record
    while node is not None and node.id not in seen:
        found.append(node)
        seen.add(node.id)
        parent = node.member_of_id if isinstance(node, Party) else node.part_of_id
        node = up.get(parent) if parent else None
    return found


def is_inside[R: (Party, Place)](record: R, above: UUID, up: Mapping[UUID, R]) -> bool:
    """Whether a record is the one ``above``, or a part of it."""
    return any(r.id == above for r in chain_up(record, up))


def _inside[R: (Party, Place)](record: R, up: Mapping[UUID, R]) -> tuple[UUID, ...]:
    """The record and what is inside it: what it cannot be part of."""
    return tuple(r.id for r in up.values() if is_inside(r, record.id, up))


def place_cell(s: Sheet, place_id: UUID | None) -> Cell:
    place = s.read.places.get(place_id) if place_id else None
    if place is None:
        return Cell()
    return Cell(text=place.name, value=str(place.id), link=Link("place", place.id))


def party_cells(s: Sheet, party: Party) -> dict[str, Cell]:
    """Each field of a party but its name, by its key, edited where it is read. A merged
    party is kept for its history, and is not edited."""

    def named(
        field: str, party_id: UUID | None, none: str, omits: tuple[UUID, ...]
    ) -> Cell:
        write = Write(route="party", field=field)
        picker = search_picker(write, "parties", none, omits)
        return evolve(party_cell(s, party_id), picker=picker)

    me = (party.id,)

    cells = {
        "kind": Cell(
            text=PARTY_KINDS[party.kind],
            value=party.kind,
            picker=menu("kind", choices_of(PARTY_KINDS), "party"),
        ),
        "trade": text_cell(party.trade, "trade", "party"),
        "other_names": other_names_cell(party.other_names, "party"),
        "member_of": named(
            "member_of_id", party.member_of_id, NONE, _inside(party, s.read.parties)
        ),
        "reach_by": named("reach_by_id", party.reach_by_id, NO_ONE, me),
        "referred_by": named("referred_by_id", party.referred_by_id, NO_ONE, me),
        "license": text_cell(party.license, "license", "party"),
        "person": evolve(
            person_cell(s, party.person_id) if party.person_id else Cell(),
            picker=menu("person_id", (*s.people_choices, Choice(None, "No")), "party"),
        ),
    }
    if party.merged_into_id is None:
        return cells
    return {key: evolve(cell, picker=None) for key, cell in cells.items()}


def place_cells(s: Sheet, place: Place) -> dict[str, Cell]:
    """Each field of a place but its name, by its key, edited where it is read."""
    part_of = Write(route="place", field="part_of_id")
    return {
        "part_of": evolve(
            place_cell(s, place.part_of_id),
            picker=search_picker(
                part_of, "places", NONE, _inside(place, s.read.places)
            ),
        ),
        "other_names": other_names_cell(place.other_names, "place"),
        "area": text_cell(place.area_key, "area_key", "place"),
    }


def add_place(within: UUID | None = None) -> Add:
    """An Add of a place, inside another or not."""
    defaults = {"part_of_id": str(within)} if within else {}
    return Add(label="Add place", type="place", defaults=defaults, name_label=NAME)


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
    found = {p.id: PartyWork(p) for p in by_name(s.read.live_parties)}
    for item in s.in_order(open_work(s.read.items.values())):
        doer = found.get(item.doer_party_id) if item.doer_party_id else None
        if doer is not None:
            doer.does.append(item)
        waited = (
            found.get(item.waiting_on_party_id) if item.waiting_on_party_id else None
        )
        if waited is not None:
            waited.waited.append(item)
    return list(found.values())


_PARTY_A: Final = (
    col("title", "Name", "title", None, TITLE_MIN),
    col("kind", "Kind", "text", 96, 80, 4),
    col("trade", "Trade", "text", 160, 120, 3),
    col("open_work", "Open work", "count", 96, 80, align="end"),
    col("waits", "Waiting", "text", 240, 160, 2),
    col("projects", "Projects", "text", 240, 160, 1),
    col("reach_by", "Reach by", "text", 180, 120, 5, hidden=True),
    col("member_of", "Part of", "text", 160, 120, 6, hidden=True),
    col("referred_by", "Referred by", "text", 160, 120, 7, hidden=True),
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
    asked = waited.asked_on if waited else None
    n = len(work.open_work)
    projects = [p.title for i in work.open_work if (p := s.project(i)) is not None]
    cells = party_cells(s, party)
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
                detail=cells["other_names"].text,
                link=Link("party", party.id),
            ),
            **{c.key: cells[c.key] for c in _PARTY_A if c.key in cells},
            "open_work": count_cell(n),
            "waits": evolve(
                item_cell(s, waited),
                detail=f"asked {day_text(asked, s.today)}" if asked else None,
            ),
            "projects": names_cell(projects),
        },
        meta=dotted(PARTY_KINDS[party.kind], party.trade),
    )


def party_spec(s: Sheet) -> ListSpec[PartyWork]:
    kinds = Ask(field="kind", label="Kind", choices=choices_of(PARTY_KINDS))
    adds = (Add(label="Add person or firm", type="party", ask=kinds, name_label=NAME),)
    sorts: tuple[Sort[PartyWork], ...] = (
        Sort("title", "Name", lambda w: w.party.name.casefold()),
        Sort("open_work", "Open work", lambda w: len(w.open_work), "descending"),
        Sort("asked", "Asked", _first_asked, only_in_views=True),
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
            empty=Empty(title="No people or firms"),
        ),
        View(
            key="waiting",
            label="Waiting on",
            holds=lambda w: bool(w.waited),
            sort="asked",
            group="none",
            columns=_PARTY_B,
            empty=Empty(title="We wait on no one"),
            adds=False,
            sorts=(*every, "asked"),
        ),
        View(
            key="working",
            label="With work",
            holds=lambda w: bool(w.open_work),
            sort="title",
            group="kind",
            columns=_PARTY_A,
            empty=Empty(title="No one has open work"),
            adds=False,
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
                    Group(
                        key=k,
                        label=label,
                        adds=(
                            Add(
                                label=add,
                                type="party",
                                defaults={"kind": k},
                                name_label=NAME,
                            ),
                        ),
                    )
                    for k, (label, add) in _KIND_GROUPS.items()
                ],
            ),
            ungrouped("People and firms", adds),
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
            Filter("project", "Project", lambda w: project_options(s, w.open_work)),
        ),
        row=lambda w, g: party_row(s, w, g),
        search=lambda w: folded(w.party.name, *w.party.other_names, w.party.trade),
        adds=adds,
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
    for item in s.in_order(open_work(s.read.items.values())):
        for place in s.places_of.get(item.id, ()):
            for node in chain_up(place, places):
                at.setdefault(node.id, []).append(item)
    return [
        PlaceWork(p, list({i.id: i for i in at.get(p.id, [])}.values()))
        for p in by_name(places.values())
    ]


_PLACE_COLUMNS: Final = (
    col("title", "Place", "title", None, TITLE_MIN),
    col("part_of", "Part of", "text", 160, 120, 3),
    col("firms", "Firms", "text", 240, 160, 2),
    col("open_work", "Open work", "count", 96, 80, align="end"),
    col("projects", "Projects", "text", 240, 160, 1),
    col("other_names", "Other names", "text", 180, 120, 4, hidden=True),
)
TOP: Final = "top"


def place_avatar(place: Place) -> Avatar:
    return Avatar(initials(place.name), "place")


def place_row(s: Sheet, work: PlaceWork, group: str) -> Row:
    place = work.place
    firms = [
        party.name
        for i in work.work
        if i.doer_party_id
        and (party := s.read.parties.get(i.doer_party_id)) is not None
        and party.kind != "person"
    ]
    n = len(work.work)
    cells = place_cells(s, place)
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
                avatar=place_avatar(place),
                link=Link("place", place.id),
            ),
            **{c.key: cells[c.key] for c in _PLACE_COLUMNS if c.key in cells},
            "firms": names_cell(firms),
            "open_work": count_cell(n),
            "projects": names_cell(
                p.title for i in work.work if (p := s.project(i)) is not None
            ),
        },
        meta=count_of(n, "open item", "open items") if n else None,
    )


def place_spec(s: Sheet) -> ListSpec[PlaceWork]:
    places = s.read.places
    adds = (add_place(),)

    def parent_key(w: PlaceWork) -> str:
        return str(w.place.part_of_id) if w.place.part_of_id else TOP

    def part_of_groups(keys: set[str]) -> list[Group]:
        parents = by_name(places[UUID(k)] for k in keys if k != TOP)
        return [
            Group(key=TOP, label="Not part of another place", adds=adds),
            *(
                Group(key=str(p.id), label=p.name, adds=(add_place(p.id),))
                for p in parents
            ),
        ]

    def part_of_option(w: PlaceWork) -> list[Option]:
        parent = places.get(w.place.part_of_id) if w.place.part_of_id else None
        if parent is None:
            return [Option(TOP, "Not part of another place")]
        return [Option(str(parent.id), parent.name)]

    sorts: tuple[Sort[PlaceWork], ...] = (
        Sort("title", "Place", lambda w: w.place.name.casefold()),
        Sort("open_work", "Open work", lambda w: len(w.work), "descending"),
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
                empty=Empty(title="No places"),
            ),
            View(
                key="with_work",
                label="With work",
                holds=lambda w: bool(w.work),
                sort="title",
                group="part_of",
                columns=_PLACE_COLUMNS,
                empty=Empty(title="No place has open work"),
                adds=False,
            ),
        ),
        sorts=sorts,
        group_bys=(
            GroupBy(
                key="part_of", label="Part of", of=parent_key, groups=part_of_groups
            ),
            ungrouped("Places", adds),
        ),
        filters=(
            Filter(key="part_of", label="Part of", values=part_of_option),
            Filter("project", "Project", lambda w: project_options(s, w.work)),
        ),
        row=lambda w, g: place_row(s, w, g),
        search=lambda w: folded(w.place.name, *w.place.other_names),
        adds=adds,
    )


# -- Captures ---------------------------------------------------------------------


@define(frozen=True, slots=True)
class Handled:
    """A capture, with the person's change that filed or dismissed it, if any."""

    capture: Capture
    change: Change | None = None


_CAPTURE_A: Final = (
    col("title", "What", "title", None, TITLE_MIN),
    who_col("whose", "Whose", 2),
    col("captured", "Added", "date", 92, 80, 1),
    col("actions", "", "actions", 168, 168, align="end"),
)
_CAPTURE_B: Final = (
    col("title", "What", "title", None, TITLE_MIN),
    who_col("whose", "Whose", 3),
    col("filed_onto", "Filed onto", "text", 240, 160),
    col("handled", "Filed", "text", 200, 140, 2),
    col("captured", "Added", "date", 92, 80, 1),
    col("actions", "", "actions", 96, 96, align="end"),
)
_CAPTURE_C: Final = (
    col("title", "What", "title", None, TITLE_MIN),
    who_col("whose", "Whose", 3),
    col("reason", "Reason", "text", 280, 160),
    col("handled", "Dismissed", "text", 200, 140, 2),
    col("captured", "Added", "date", 92, 80, 1),
    col("actions", "", "actions", 96, 96, align="end"),
)


def capture_title_cell(capture: Capture) -> Cell:
    return Cell(text=one_line(capture.text), value=capture.text, title=capture.text)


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
            "title": capture_title_cell(capture),
            "whose": person_cell(s, capture.person_id),
            "captured": evolve(at_cell(s, at), title=at.isoformat()),
            "filed_onto": item_cell(s, filed),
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
        return [
            evolve(g, folded=g.key != str(reader))
            for g in sorted(person_groups(s), key=lambda g: g.key != str(reader))
        ]

    sorts: tuple[Sort[Handled], ...] = (
        Sort("newest", "Newest first", lambda h: h.capture.captured_at, "descending"),
        Sort(
            "handled",
            "Handled",
            lambda h: h.change.at if h.change else None,
            "descending",
            only_in_views=True,
        ),
    )
    handled_sorts = ("handled",)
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
                empty=Empty(title="Inbox is empty"),
            ),
            View(
                key="filed",
                label="Filed",
                holds=lambda h: h.capture.filed_item_id is not None,
                sort="handled",
                group="none",
                columns=_CAPTURE_B,
                empty=Empty(title="None filed"),
                sorts=handled_sorts,
            ),
            View(
                key="dismissed",
                label="Dismissed",
                holds=lambda h: h.capture.dismissed_reason is not None,
                sort="handled",
                group="none",
                columns=_CAPTURE_C,
                empty=Empty(title="None dismissed"),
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
            ungrouped("Inbox"),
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
    )
