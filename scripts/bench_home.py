"""Seed a household's Home records at scale and time each read the web makes.

Run from the project root against a fresh, empty database:

    uv run python -m scripts.bench_home --database-url <url> --out after.json
    uv run python -m scripts.bench_home --database-url <url> --compare before.json

The app's own startup migrates the database to head. Alice and Bob are set up, signed
in, and given tokens through the API; the Home records go in as plain SQL inserts from
a fixed seed, so the seed does not depend on the use cases or repositories. Dates fall
around the day of the run. Each read is a request to the app through an in-process
ASGI client, so its time covers authentication, the use case, and the response body,
but no network. A SQLAlchemy listener counts each read's SQL statements.
"""

import argparse
import asyncio
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from http import HTTPStatus
import json
import os
from pathlib import Path
import random
import statistics
import sys
import time
from typing import Any, Final
from uuid import UUID

from attrs import define, field
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

# Ensure project root is on sys.path when invoked directly
project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.application.use_cases._shared.household_clock import (  # ruff: ignore[module-import-not-at-top-of-file, import-private-name]
    household_date,
)
from src.config.settings import get_settings  # ruff: ignore[module-import-not-at-top-of-file]
from src.infrastructure.persistence.database.db_connection import (  # ruff: ignore[module-import-not-at-top-of-file]
    reset_engine_cache,
)
from src.interface.api.app import create_app  # ruff: ignore[module-import-not-at-top-of-file]
from src.interface.api.rate_limit import get_login_limiter  # ruff: ignore[module-import-not-at-top-of-file]

type Row = dict[str, object]

PASSWORDS: Final = {"Alice": "bench-alice-password", "Bob": "bench-bob-password"}
START_DAYS: Final = 365
TOKENS: Final = ("alice-helper", "bob-helper")
# An item's fields that later writes change.
EDITED: Final = ("title", "notes", "expect_by", "target", "lead_time_days")
CLOSED: Final = frozenset({"done", "dropped", "merged"})
UNFINISHED: Final = frozenset({"open", "on_hold"})

# The share of new items that are each kind; a decision comes with its options.
ITEM_MIX: Final = {"decision": 12, "step": 23, "task": 65}
MIN_OPTIONS: Final = 2
CAPTURE_MIX: Final = {"filed": 40, "dismissed": 20, "open": 40}
# The share of later writes that are a person's edit; the rest each start an agent's
# run, whose writes go to these kinds of record.
PERSON_EDIT: Final = 0.92
AGENT_MIX: Final = {"item_date": 10, "party": 1, "item": 89}
# In turn: a person, a firm in the Builders group, a firm with another name, firms.
PARTY_ROLES: Final = ("person", "builder", "known as", "firm", "firm")
# Each kind's statuses now; an option's follow its decision.
STATUS_MIX: Final = {
    "project": {"open": 80, "on_hold": 5, "proposed": 5, "done": 10},
    "decision": {"open": 45, "decided": 25, "final": 15, "proposed": 10, "dropped": 5},
    "task": {"open": 55, "done": 25, "on_hold": 6, "dropped": 6, "proposed": 8},
}

# Invented household words: no real place, firm, or person.
PHASES: Final = ("Plan", "Strip out", "Build", "Finish", "Settle in")
AREAS: Final = (
    "Kitchen", "Bathroom", "Garden", "Garage", "Roof", "Basement", "Deck",
    "Nursery", "Office", "Laundry", "Hallway", "Attic", "Driveway", "Porch",
    "Bedroom", "Shed", "Patio", "Pantry", "Stairs", "Fence",
)  # fmt: skip
PROJECT_KINDS: Final = ("refresh", "repairs", "upgrade", "remodel")
VERBS: Final = (
    "Get quotes for", "Measure", "Order", "Install", "Paint", "Book a visit about",
    "Pick up", "Clean", "Inspect", "Seal", "Replace", "Fix", "Sand", "Patch",
)  # fmt: skip
THINGS: Final = (
    "tiles", "cabinets", "fence posts", "gutters", "light fixtures", "faucet",
    "shelves", "flooring", "windows", "door", "outlets", "drywall", "paint samples",
    "permit forms", "insulation", "dishwasher", "railing", "skylight", "trim",
)  # fmt: skip
MATERIALS: Final = (
    "Oak", "Pine", "Cedar", "Composite", "Steel", "Vinyl", "Slate", "Stone",
    "Brick", "Glass", "Bamboo", "Cork",
)  # fmt: skip
FIRMS: Final = (
    "Oak Ridge", "Bright Spark", "Blue Pine", "Cedar Lane", "North Star",
    "Riverbend", "Summit", "Maple Leaf", "Clearwater", "Granite Peak",
    "Silver Birch", "Red Barn", "Hilltop", "Lakeside",
)  # fmt: skip
TRADES: Final = (
    "Roofing", "Electric", "Plumbing", "Builders", "Landscaping", "Painting",
    "Glass", "Flooring", "Fencing", "Heating",
)  # fmt: skip
PEOPLE: Final = (
    "Carol", "Dan", "Erin", "Frank", "Grace", "Heidi", "Ivan", "Judy", "Mallory",
    "Niaj", "Olivia", "Peggy", "Rupert", "Sybil", "Trent", "Victor", "Walter",
)  # fmt: skip
PLACE_PARTS: Final = ("north wall", "cupboard", "corner", "floor", "window")
WHYS: Final = (
    "Quote came in", "Agreed on the call", "Saw it on the walk-through",
    "Moving it along", "The supplier wrote back", "Plans changed",
    "Weekend clean-up", "Keeping the list honest",
)  # fmt: skip
SOURCES: Final = ("email", "text thread", "call notes", "quote PDF", "calendar")
NOTES: Final = (
    "Ask about the warranty.", "Needs two people.", "Check the measurements first.",
    "Leftover stock in the garage.", "Wait for dry weather.", "Bring the ladder.",
)  # fmt: skip
CAPTURES: Final = (
    "Squeaky hinge on the back door", "Look at solar lights", "Gutter leaks at corner",
    "Ask Carol about the ladder", "Moss on the north path", "Spare key for the shed",
)  # fmt: skip
LABELS: Final = ("morning-check", "inbox-sweep", "quote-reader", None)


def _uuid(rng: random.Random) -> str:
    return str(UUID(int=rng.getrandbits(128), version=4))


def _weighted(rng: random.Random, weights: dict[str, int]) -> str:
    return rng.choices(list(weights), list(weights.values()))[0]


@define
class _Item:
    row: Row
    created: datetime
    owner: str
    children: list[_Item] = field(factory=list)

    @property
    def id(self) -> str:
        return str(self.row["id"])

    @property
    def type(self) -> object:
        return self.row["type"]

    def below(self) -> list[_Item]:
        return [x for kid in self.children for x in (kid, *kid.below())]


@define
class _Edit:
    """A later write to one record: a person's, or an agent's in a run."""

    at: datetime
    actor: Row
    kind: str
    record_id: str
    fields: tuple[str, ...]
    undone: bool = False

    @property
    def cost(self) -> int:
        """The changes it makes, its undo's included."""
        return len(self.fields) * (2 if self.undone else 1)


@define
class Seed:
    """The rows of each table, built from one random seed."""

    rng: random.Random
    now: datetime
    today: date
    alice: str
    bob: str
    tables: dict[str, list[Row]] = field(factory=dict)
    items: list[_Item] = field(factory=list)
    changes: list[Row] = field(factory=list)
    # Values a later write may change, by (record kind, record id, field).
    current: dict[tuple[str, str, str], object] = field(factory=dict)

    def rows(self, table: str) -> list[Row]:
        return self.tables.setdefault(table, [])

    def day(self, low: int, high: int) -> str:
        return (self.today + timedelta(days=self.rng.randint(low, high))).isoformat()

    def after(self, start: datetime, days: float | None = None) -> datetime:
        """A time after ``start``: within ``days``, else before now."""
        span = (self.now - start).total_seconds()
        if days is not None:
            span = min(span, days * 86400)
        return start + timedelta(seconds=self.rng.uniform(0, max(span, 0)))

    def chance(self, p: float) -> bool:
        return self.rng.random() < p

    def person(self, person_id: str | None = None) -> Row:
        return {
            "actor_kind": "person",
            "person_id": person_id or self.rng.choice((self.alice, self.bob)),
            "channel": self.rng.choice(("web", "web", "web", "chat")),
        }

    def agent(self, for_person: str) -> Row:
        return {
            "actor_kind": "agent",
            "for_person_id": for_person,
            "token_name": TOKENS[1] if for_person == self.bob else TOKENS[0],
            "role": "agent-write",
            "channel": "mcp",
            "agent_label": self.rng.choice(LABELS),
            "source": self.rng.choice(SOURCES),
        }

    def anyone(self, agent_share: float, for_person: str | None = None) -> Row:
        who = for_person or self.rng.choice((self.alice, self.bob))
        if self.chance(agent_share):
            return self.agent(who)
        return self.person(who)

    def write(
        self,
        at: datetime,
        actor: Row,
        kind: str,
        record_id: str,
        values: Sequence[tuple[str, object, object]],
        **extra: object,
    ) -> list[Row]:
        """One write's changes, one per field, all at one time."""
        why = self.rng.choice(WHYS)
        made: list[Row] = []
        for name, old, new in values:
            made.append({
                "id": _uuid(self.rng),
                "at": at.astimezone(UTC).isoformat(),
                "record_kind": kind,
                "record_id": record_id,
                "field": name,
                "old_value": None if old is None else str(old),
                "new_value": None if new is None else str(new),
                "why": why,
                "state": "applied",
                **actor,
                **extra,
            })
        self.changes.extend(made)
        return made

    def made(self, at: datetime, actor: Row, kind: str, row: Row) -> None:
        """The write that made a record, with each field it was made with."""
        skip = {"id", "created_at", "decided_by", "outcome", "merged_into_id"}
        values = [
            (k, None, f"W-{v}" if k == "ref" else v)
            for k, v in row.items()
            if k not in skip and v not in {None, ""}
        ]
        self.write(at, actor, kind, str(row["id"]), values)


def build_seed(alice: str, bob: str, *, items: int, changes: int, seed: int) -> Seed:
    """A household's Home records: phases, parties, places, about ``items`` items,
    their blockers, dates, places, captures, and ``changes`` change rows when the
    records leave room for them."""
    now = datetime.now(UTC) - timedelta(hours=1)
    rng = random.Random(seed)  # ruff: ignore[suspicious-non-cryptographic-random-usage] (a repeatable household, not a secret)
    built = Seed(rng, now, household_date(now), alice, bob)
    _named_records(built, parties=max(4, items // 10), places=max(3, items // 20))
    _item_tree(built, items)
    _statuses(built)
    _blockers(built, items // 5)
    _dates(built)
    _item_places(built, items // 4)
    _captures(built, max(2, items // 10))
    _edits(built, changes - len(built.changes))
    _finish(built)
    return built


def _named_records(seed: Seed, *, parties: int, places: int) -> None:
    """The phases, about ``parties`` parties (Alice's and Bob's, a group, firms, and
    people), and about ``places`` places, some part of another."""
    rng = seed.rng

    def new(table: str, **fields: object) -> Row:
        row: Row = {"id": _uuid(rng), **fields}
        if table != "phases":
            row.setdefault("other_names", "")
        seed.rows(table).append(row)
        return row

    for position, name in enumerate(PHASES):
        start = 30 * position - 90
        new(
            "phases",
            name=name,
            position=position,
            starts_on=seed.day(start, start),
            ends_on=seed.day(start + 29, start + 29),
        )
    new("parties", name="Alice", kind="person", person_id=seed.alice)
    new("parties", name="Bob", kind="person", person_id=seed.bob)
    builders = new("parties", name="Builders", kind="group")
    firms = [f"{a} {b}" for a in FIRMS for b in TRADES]
    rng.shuffle(firms)
    for n in range(parties - 3):
        role = PARTY_ROLES[n % len(PARTY_ROLES)]
        if role == "person" and n // len(PARTY_ROLES) < len(PEOPLE):
            new("parties", name=f"{PEOPLE[n // len(PARTY_ROLES)]} Doe", kind="person")
            continue
        # Past the pool, a firm name repeats with a branch number.
        name = firms[n % len(firms)]
        if n >= len(firms):
            name += f" {n // len(firms) + 1}"
        new(
            "parties",
            name=name,
            kind="firm",
            trade=next(t for t in TRADES if t in name).lower(),
            other_names=f"{name} Ltd" if role == "known as" else "",
            member_of_id=builders["id"] if role == "builder" else None,
        )
    areas = [new("places", name=a, area_key=a.lower()) for a in AREAS[:places]]
    while len(seed.rows("places")) < places:
        whole = rng.choice(areas)
        part = f"{whole['name']} {rng.choice(PLACE_PARTS)} {len(seed.rows('places'))}"
        new("places", name=part, part_of_id=whole["id"])
    made_at = seed.now - timedelta(days=START_DAYS)
    for kind, table in (("phase", "phases"), ("party", "parties"), ("place", "places")):
        for row in seed.rows(table):
            seed.made(seed.after(made_at, 10), seed.person(seed.alice), kind, row)
    for row in seed.rows("parties"):
        seed.current["party", str(row["id"]), "trade"] = row.get("trade")


def _item_tree(seed: Seed, n_items: int) -> None:
    """Projects, then tasks, decisions with options, and steps under tasks."""
    rng, start = seed.rng, seed.now - timedelta(days=START_DAYS)
    parties = [str(p["id"]) for p in seed.rows("parties")]
    phases = [str(p["id"]) for p in seed.rows("phases")]

    def add(
        item_type: str, parent: _Item | None, title: str, **fields: object
    ) -> _Item:
        created = seed.after(parent.created if parent else start, 20 if parent else 200)
        row: Row = {
            "id": _uuid(rng),
            "ref": len(seed.items) + 1,
            "type": item_type,
            "title": title,
            "parent_id": parent.id if parent else None,
            "status": "open",
            "notes": rng.choice(NOTES) if seed.chance(0.4) else "",
            "position": len(parent.children) if parent else None,
            "created_at": created.isoformat(),
            **fields,
        }
        owner = str(fields.get("owner_person_id") or (parent.owner if parent else ""))
        item = _Item(row, created, owner)
        seed.items.append(item)
        if parent:
            parent.children.append(item)
        return item

    def task(parent: _Item) -> None:
        fields: Row = {
            "doer_party_id": rng.choice(parties) if seed.chance(0.4) else None
        }
        if seed.chance(0.15):
            fields |= {
                "waiting_on_party_id": rng.choice(parties),
                "asked_on": seed.day(-30, -1),
            }
        if seed.chance(0.05):
            fields |= {
                "firm_due": seed.day(0, 90),
                "firm_due_set_by_party_id": rng.choice(parties),
                "miss_cost": "We lose the booking",
            }
        fields |= {
            "expect_by": seed.day(-20, 60) if seed.chance(0.3) else None,
            "target": seed.day(-30, 120) if seed.chance(0.25) else None,
            "lead_time_days": rng.randint(1, 30) if seed.chance(0.15) else None,
        }
        add("task", parent, f"{rng.choice(VERBS)} {rng.choice(THINGS)}", **fields)

    def decision(parent: _Item, options: int) -> None:
        thing = rng.choice(THINGS)
        made = add(
            "decision",
            parent,
            f"Which {thing}?",
            owner_person_id=rng.choice((seed.alice, seed.bob)),
            pick=rng.choice(("one", "one", "any")),
        )
        for material in rng.sample(MATERIALS, options):
            add("option", made, f"{material} {thing}")
        if seed.chance(0.15):
            made.row |= {
                "firm_due": seed.day(5, 60),
                "firm_due_set_by_party_id": rng.choice(parties),
                "miss_cost": "The crew moves on",
                "fallback_option_id": made.children[0].id,
            }

    projects = [
        add(
            "project",
            None,
            f"{AREAS[n % len(AREAS)]} {PROJECT_KINDS[n // len(AREAS) % 4]}",
            owner_person_id=rng.choice((seed.alice, seed.bob)),
            phase_id=rng.choice(phases),
            priority=rng.choice(("must", "should", "should", "could", "wont")),
            area_key=AREAS[n % len(AREAS)].lower() if seed.chance(0.5) else None,
            target=seed.day(0, 180) if seed.chance(0.3) else None,
            shared_with=rng.choice(("owners", "viewers", None, None)),
        )
        for n in range(max(1, n_items // 15))
    ]
    while len(seed.items) < n_items:
        made, left = _weighted(rng, ITEM_MIX), n_items - len(seed.items)
        if made == "decision" and left > MIN_OPTIONS:
            decision(rng.choice(projects), min(left - 1, rng.randint(MIN_OPTIONS, 3)))
        elif made == "step" and len(seed.items) > len(projects):
            parent = rng.choice(seed.items[len(projects) :])
            task(parent if parent.type in {"task", "option"} else rng.choice(projects))
        else:
            task(rng.choice(projects))


def _statuses(seed: Seed) -> None:
    """Each item's status now, the write that made it, and the write that moved it."""
    final = {
        i.id: _weighted(seed.rng, STATUS_MIX.get(str(i.type), STATUS_MIX["task"]))
        for i in seed.items
    }
    _decide(seed, final)
    # Nothing closed has open work under it.
    for item in reversed(seed.items):
        below = item.below()
        if final[item.id] in CLOSED and any(final[k.id] in UNFINISHED for k in below):
            final[item.id] = "open"
    _merge(seed, final)
    for item in seed.items:
        first = "proposed" if final[item.id] == "proposed" else "open"
        item.row["status"] = first
        maker = seed.anyone(0.6 if first == "proposed" else 0.15, item.owner or None)
        seed.made(item.created, maker, "item", item.row)
        for name in EDITED:
            seed.current["item", item.id, name] = item.row.get(name)
        if final[item.id] != first:
            moved = [("status", first, final[item.id])] + [
                (k, None, item.row[k])
                for k in ("decided_by", "outcome", "merged_into_id")
                if item.row.get(k)
            ]
            at = seed.after(item.created, 60)
            seed.write(at, seed.anyone(0.2, item.owner or None), "item", item.id, moved)
        item.row["status"] = final[item.id]


def _decide(seed: Seed, final: dict[str, str]) -> None:
    """A decided or final decision chose one option, or two when it picks any, and
    dropped the rest with the work under them; an open one's options are open."""
    for item in (i for i in seed.items if i.type == "decision"):
        options = [k for k in item.children if k.type == "option"]
        chosen = options[:1] if item.row["pick"] == "one" else options[:2]
        decided = final[item.id] in {"decided", "final"}
        for option in options:
            if decided:
                final[option.id] = "decided" if option in chosen else "dropped"
            else:
                final[option.id] = (
                    "proposed" if final[item.id] == "proposed" else "open"
                )
            if final[option.id] == "dropped":
                final |= {k.id: "dropped" for k in option.below()}
        if decided:
            item.row |= {
                "decided_by": seed.rng.choice((seed.alice, seed.bob, "both")),
                "outcome": f"Going with {chosen[0].row['title']}",
            }


def _merge(seed: Seed, final: dict[str, str]) -> None:
    """One task in a hundred, with nothing under it, merged into a sibling task."""
    leaves = [i for i in seed.items if i.type == "task" and not i.children]
    for item in seed.rng.sample(leaves, min(len(leaves), len(seed.items) // 100)):
        into = next(
            (k for k in seed.items if k.row["parent_id"] == item.row["parent_id"]
             and k.type == "task" and k is not item and final[k.id] != "merged"),
            None,
        )  # fmt: skip
        if into is not None:
            final[item.id] = "merged"
            item.row["merged_into_id"] = into.id


def _blockers(seed: Seed, count: int) -> None:
    """Blockers within a project, each blocked item made after its blocker."""
    rng = seed.rng
    work: dict[str, list[_Item]] = {}
    for project in (i for i in seed.items if i.type == "project"):
        work[project.id] = [
            k for k in project.below() if k.type in {"task", "decision"}
        ]
    lists = [w for w in work.values() if len(w) > 1]
    pairs: set[tuple[str, str]] = set()
    for _ in range(count * 3):
        if len(pairs) >= count or not lists:
            break
        pair: list[_Item] = rng.sample(rng.choice(lists), 2)
        blocker, item = sorted(pair, key=lambda i: i.created)
        if (item.id, blocker.id) in pairs:
            continue
        pairs.add((item.id, blocker.id))
        ref = f"W-{blocker.row['ref']}"
        added, ended = _added(seed, item, "blocker", ("blocked_by", ref), ends=0.2)
        seed.rows("item_blockers").append({
            "id": _uuid(rng),
            "item_id": item.id,
            "blocker_id": blocker.id,
            "added_change_id": added,
            "ended_change_id": ended,
        })


def _added(
    seed: Seed, item: _Item, kind: str, value: tuple[str, object], *, ends: float
) -> tuple[object, object]:
    """The change that added a blocker or a place to the item, and the one that
    ended it, when one did (``ends`` of them)."""
    name, new = value
    at = seed.after(item.created, 30)
    actor = seed.anyone(0.2, item.owner)
    added = seed.write(at, actor, kind, item.id, [(name, None, new)])[0]["id"]
    if not seed.chance(ends):
        return added, None
    ended = seed.write(
        seed.after(at, 60), seed.person(), kind, item.id, [(name, new, None)]
    )
    return added, ended[0]["id"]


def _dates(seed: Seed) -> None:
    rng = seed.rng
    for item in (i for i in seed.items if i.type == "task" and seed.chance(0.3)):
        for kind in rng.sample(
            ("start", "finish", "booked", "started"), rng.randint(1, 2)
        ):
            value = seed.day(-60, 0) if kind == "started" else seed.day(-60, 90)
            source = rng.choice(SOURCES)
            seed.rows("item_dates").append({
                "id": _uuid(rng),
                "item_id": item.id,
                "kind": kind,
                "source": source,
                "confirmed_on": seed.day(-20, 0) if seed.chance(0.4) else None,
            })
            seed.current["item_date", item.id, kind] = value
            values = [(kind, None, value), (f"{kind}_source", None, source)]
            seed.write(
                seed.after(item.created, 30),
                seed.anyone(0.25, item.owner),
                "item_date",
                item.id,
                values,
            )


def _item_places(seed: Seed, count: int) -> None:
    rng = seed.rng
    places = seed.rows("places")
    work = [i for i in seed.items if i.type != "option"]
    taken: set[tuple[str, str]] = set()
    for _ in range(count):
        item, place = rng.choice(work), rng.choice(places)
        if (item.id, str(place["id"])) in taken:
            continue
        taken.add((item.id, str(place["id"])))
        _, ended = _added(seed, item, "item_place", ("place", place["name"]), ends=0.15)
        seed.rows("item_places").append({
            "id": _uuid(rng),
            "item_id": item.id,
            "place_id": place["id"],
            "ended_change_id": ended,
        })


def _captures(seed: Seed, count: int) -> None:
    """Captures from the phone: open, filed as an item, or dismissed."""
    rng = seed.rng
    tasks = [i for i in seed.items if i.type == "task"]
    for n in range(count):
        row: Row = {
            "id": _uuid(rng),
            "person_id": rng.choice((seed.alice, seed.bob)),
            "text": f"{rng.choice(CAPTURES)} ({n})",
        }
        at = seed.after(seed.now - timedelta(days=200))
        row["captured_at"] = at.isoformat()
        actor = seed.person(str(row["person_id"])) | {"channel": "notice"}
        seed.write(at, actor, "capture", str(row["id"]), [("text", None, row["text"])])
        outcome, later = _weighted(rng, CAPTURE_MIX), seed.after(at, 14)
        if outcome == "filed" and tasks:
            item = rng.choice(tasks)
            row["filed_item_id"] = item.id
            filer = seed.anyone(0.3, item.owner)
            seed.write(
                later,
                filer,
                "capture",
                str(row["id"]),
                [("filed_as", None, f"W-{item.row['ref']}")],
            )
            seed.write(
                later,
                filer,
                "item",
                item.id,
                [("capture", None, row["text"])],
                value_read=row["id"],
            )
        elif outcome == "dismissed":
            row["dismissed_reason"] = "Not needed after all"
            seed.write(
                later,
                seed.person(str(row["person_id"])),
                "capture",
                str(row["id"]),
                [("dismissed", None, row["dismissed_reason"])],
            )
        seed.rows("captures").append(row)


def _edits(seed: Seed, budget: int) -> None:
    """Later writes until the log holds ``budget`` more changes: people's edits, and
    agents' in runs (``_agent_run``). A tenth of the agents' item writes are undone
    by the item's owner."""
    rng = seed.rng
    edits: list[_Edit] = []
    while budget > 0:
        if not seed.chance(PERSON_EDIT):
            run = _agent_run(seed, budget)
            edits += run
            budget -= sum(e.cost for e in run)
            continue
        item = rng.choice(seed.items)
        names = tuple(rng.sample(EDITED, min(budget, rng.randint(1, 2))))
        edits.append(
            _Edit(seed.after(item.created), seed.person(), "item", item.id, names)
        )
        budget -= len(names)
    owners = {i.id: i.owner for i in seed.items}
    for edit in sorted(edits, key=lambda e: e.at):
        key = (edit.kind, edit.record_id)
        values = [(n, seed.current[*key, n], _new_value(seed, n)) for n in edit.fields]
        state = "undone" if edit.undone else "applied"
        made = seed.write(edit.at, edit.actor, *key, values, state=state)
        seed.current |= {(*key, n): new for n, _, new in values}
        if edit.undone:
            undo_at = edit.at + timedelta(minutes=rng.uniform(30, 600))
            back = [(n, new, old) for n, old, new in values]
            undo = seed.write(undo_at, seed.person(owners[edit.record_id]), *key, back)
            for change, undone in zip(undo, made, strict=True):
                change["reverses_change_id"] = undone["id"]
            seed.current |= {(*key, n): old for n, old, _ in values}


def _agent_run(seed: Seed, budget: int) -> list[_Edit]:
    """One agent's run: a few to a couple of dozen writes minutes apart, mostly to
    the items of the person it acts for, at most ``budget`` changes."""
    rng = seed.rng
    who = rng.choice((seed.alice, seed.bob))
    token, at = seed.agent(who), seed.after(seed.now - timedelta(days=300), 299)
    owned = [i.id for i in seed.items if i.owner == who and i.created < at]
    dated = sorted({(k[1], k[2]) for k in seed.current if k[0] == "item_date"})
    firms = [str(p["id"]) for p in seed.rows("parties") if p["kind"] == "firm"]
    run: list[_Edit] = []
    for _ in range(rng.randint(3, 25)):
        at += timedelta(seconds=rng.uniform(20, 300))
        kind = _weighted(rng, AGENT_MIX)
        if kind == "item_date" and dated:
            item_id, date_kind = rng.choice(dated)
            edit = _Edit(at, token, kind, item_id, (date_kind,))
        elif kind == "party" and firms:
            edit = _Edit(at, token, kind, rng.choice(firms), ("trade",))
        elif owned:
            names = tuple(rng.sample(EDITED, rng.randint(1, 2)))
            edit = _Edit(at, token, "item", rng.choice(owned), names, seed.chance(0.1))
        else:
            continue
        if edit.cost > budget - sum(e.cost for e in run):
            break
        run.append(edit)
    return run


def _new_value(seed: Seed, name: str) -> object:
    rng = seed.rng
    match name:
        case "title":
            return f"{rng.choice(VERBS)} {rng.choice(THINGS)}"
        case "notes":
            return " ".join(rng.sample(NOTES, rng.randint(1, 3)))
        case "lead_time_days":
            return rng.randint(1, 30)
        case "trade":
            return rng.choice(TRADES).lower()
        case _:
            return seed.day(-30, 120)


def _finish(seed: Seed) -> None:
    """Each record takes the values its newest writes left; the log runs in time order."""
    for item in seed.items:
        for name in EDITED:
            item.row[name] = seed.current["item", item.id, name]
    seed.tables["items"] = [i.row for i in seed.items]
    for row in seed.rows("item_dates"):
        row["value"] = seed.current["item_date", str(row["item_id"]), str(row["kind"])]
    for row in seed.rows("parties"):
        row["trade"] = seed.current["party", str(row["id"]), "trade"]
    seed.changes.sort(key=lambda c: str(c["at"]))
    seed.tables["changes"] = seed.changes


# Parents before the records that name them; each change before the rows that name it.
TABLES: Final = (
    "phases",
    "parties",
    "places",
    "items",
    "changes",
    "item_blockers",
    "item_dates",
    "item_places",
    "captures",
)


def _engine() -> AsyncEngine:
    """An engine on the configured database, with the app's connect arguments."""
    database = get_settings().database
    return create_async_engine(
        database.async_url, connect_args=dict(database.async_connect_args)
    )


async def _require_empty() -> None:
    """Raise BenchError unless the configured database has no tables, so a database
    in use is never migrated or seeded."""
    engine = _engine()
    try:
        async with engine.connect() as conn:
            found = await conn.execute(
                text(
                    "SELECT table_name FROM information_schema.tables"
                    " WHERE table_schema NOT IN ('pg_catalog', 'information_schema')"
                )
            )
            tables = sorted(str(t) for t in found.scalars())
    finally:
        await engine.dispose()
    if "alembic_version" in tables:
        raise BenchError(
            "The database has been migrated (alembic_version); give an empty one"
        )
    if tables:
        raise BenchError(
            f"The database has tables ({', '.join(tables[:5])}); give an empty one"
        )


async def insert_seed(seed: Seed) -> dict[str, int]:
    """Insert every row in one transaction, then ANALYZE the database so the planner
    knows the new sizes; the row count of each table."""
    engine = _engine()
    try:
        async with engine.begin() as conn:
            for table in TABLES:
                rows = seed.rows(table)
                if not rows:
                    continue
                columns = sorted({c for row in rows for c in row})
                sql = (
                    f"INSERT INTO {table} ({', '.join(columns)}) "  # ruff: ignore[hardcoded-sql-expression] (fixed table and column names)
                    f"VALUES ({', '.join(f':{c}' for c in columns)})"
                )
                await conn.execute(
                    text(sql), [{c: row.get(c) for c in columns} for row in rows]
                )
            await conn.execute(
                text("SELECT setval('item_ref_seq', :n)"), {"n": len(seed.items)}
            )
        async with engine.begin() as conn:
            await conn.execute(text("ANALYZE"))
    finally:
        await engine.dispose()
    return {table: len(seed.rows(table)) for table in TABLES}


@define(frozen=True, slots=True)
class Read:
    """One read the web or an agent makes, as ``person`` (Alice's session), ``sync``
    (the sync job's token), or ``agent`` (an agent's token, on the MCP endpoint)."""

    name: str
    path: str
    reader: str = "person"
    # Whether the read may be gone (404 or 405) once the reads are rewritten.
    may_go: bool = False


HOME: Final = "/api/v1/home"
READS: Final = (
    Read("first view", HOME, may_go=True),
    Read("whole read", f"{HOME}/all", may_go=True),
    Read("summary", f"{HOME}/summary"),
    Read("project page", f"{HOME}/projects/{{project}}/page", may_go=True),
    Read("record history", f"{HOME}/records/{{record}}/history"),
    Read("agent changes", f"{HOME}/agent-changes", may_go=True),
    Read("outline", f"{HOME}/outline"),
    Read("needs you", f"{HOME}/needs-you"),
    Read("counts", f"{HOME}/counts"),
    Read("pickers", f"{HOME}/pickers"),
    Read("tasks", f"{HOME}/tasks"),
    Read("tasks by date", f"{HOME}/tasks?view=by_date"),
    Read("project steps", f"{HOME}/tasks?project={{project}}"),
    Read("projects", f"{HOME}/projects"),
    Read("decisions", f"{HOME}/decisions"),
    Read("parties", f"{HOME}/parties"),
    Read("places", f"{HOME}/places"),
    Read("captures", f"{HOME}/captures"),
    Read("review", f"{HOME}/review"),
    Read("review, all", f"{HOME}/review?view=all"),
    Read("task record", f"{HOME}/tasks/{{task}}"),
    Read("project record", f"{HOME}/projects/{{project}}"),
    Read("decision record", f"{HOME}/decisions/{{decision}}"),
    Read("party record", f"{HOME}/parties/{{party}}"),
    Read("place record", f"{HOME}/places/{{place}}"),
    Read("ext export", "/api/ext/v1/home/export", "sync"),
    Read("MCP search_items", "/mcp", "agent"),
)
MCP_VERSION: Final = "2026-07-28"
SEARCH: Final[dict[str, object]] = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {
        "name": "search_items",
        "arguments": {"query": "tiles"},
        "_meta": {
            "io.modelcontextprotocol/protocolVersion": MCP_VERSION,
            "io.modelcontextprotocol/clientCapabilities": {},
        },
    },
}
MCP_HEADERS: Final = {
    "MCP-Protocol-Version": MCP_VERSION,
    "Mcp-Method": "tools/call",
    "Mcp-Name": "search_items",
    "Accept": "application/json, text/event-stream",
}


class BenchError(Exception):
    """The benchmark cannot run, or a read failed."""


GONE: Final = frozenset({HTTPStatus.NOT_FOUND, HTTPStatus.METHOD_NOT_ALLOWED})


async def _send(
    client: AsyncClient, read: Read, headers: dict[str, str], targets: dict[str, str]
) -> Response:
    if read.reader == "agent":
        return await client.post(read.path, json=SEARCH, headers=headers | MCP_HEADERS)
    return await client.get(read.path.format(**targets), headers=headers)


def _check(read: Read, response: Response) -> None:
    """Raise BenchError unless the read answered 200, and an MCP call answered a
    result that is not an error."""
    if response.status_code != HTTPStatus.OK:
        raise BenchError(f"{read.name}: {response.status_code} {response.text[:500]}")
    if read.reader == "agent":
        result = response.json().get("result")
        if not isinstance(result, dict):
            raise BenchError(f"{read.name}: no result in {response.text[:500]}")
        if result.get("isError"):  # pyright: ignore[reportUnknownMemberType]
            raise BenchError(f"{read.name}: {response.text[:500]}")


async def _time(
    client: AsyncClient,
    read: Read,
    headers: dict[str, str],
    targets: dict[str, str],
    runs: int,
) -> dict[str, Any]:
    """The read once to warm up, then ``runs`` times. Only the request is timed; each
    response is checked after it (``_check``). A read that may go and is gone is
    reported with its status and no times."""
    request = f"{'POST' if read.reader == 'agent' else 'GET'} {read.path}"
    found: dict[str, Any] = {"name": read.name, "request": request}
    response = await _send(client, read, headers, targets)
    if read.may_go and response.status_code in GONE:
        return found | {"status": response.status_code}
    _check(read, response)
    times: list[float] = []
    for _ in range(runs):
        STATEMENTS.clear()
        began = time.perf_counter()
        response = await _send(client, read, headers, targets)
        times.append((time.perf_counter() - began) * 1000)
        _check(read, response)
    return found | {
        "status": response.status_code,
        "median_ms": round(statistics.median(times), 1),
        "p95_ms": round(_p95(times), 1),
        "statements": len(STATEMENTS),
        "bytes": len(response.content),
    }


def _p95(times: list[float]) -> float:
    if len(times) == 1:
        return times[0]
    return statistics.quantiles(times, n=20, method="inclusive")[-1]


# The SQL statements run since the last clear.
STATEMENTS: Final[list[str]] = []


def _count(*args: object) -> None:
    STATEMENTS.append(str(args[2]))


async def _signed_up(client: AsyncClient) -> tuple[dict[str, str], str]:
    """Alice and Bob set up, by name; Alice's session cookie."""
    response = await client.post(
        "/api/v1/persons/setup",
        json={
            "name1": "Alice",
            "name2": "Bob",
            "password1": PASSWORDS["Alice"],
            "password2": PASSWORDS["Bob"],
        },
    )
    if response.status_code != HTTPStatus.CREATED:
        raise BenchError(f"Setting up Alice and Bob failed: {response.text}")
    persons = {p["name"]: p["id"] for p in response.json()}
    login = await client.post(
        "/api/v1/auth/login", json={"name": "Alice", "password": PASSWORDS["Alice"]}
    )
    login.raise_for_status()
    return persons, login.cookies[get_settings().auth.cookie_name]


async def _token(
    client: AsyncClient, cookie: dict[str, str], role: str, **body: object
) -> dict[str, str]:
    """Bearer headers for a new token of ``role``."""
    response = await client.post(
        "/api/v1/tokens",
        json={
            "current_password": PASSWORDS["Alice"],
            "name": f"bench-{role}",
            "role": role,
            **body,
        },
        headers=cookie,
    )
    response.raise_for_status()
    return {"Authorization": f"Bearer {response.json()['secret']}"}


def _targets(seed: Seed) -> dict[str, str]:
    """The project and the decision with the most under them, the item and the task
    with the most changes, the party that does the most, and the place with the most
    items at it."""
    per_item = Counter(
        str(c["record_id"]) for c in seed.changes if c["record_kind"] == "item"
    )

    def biggest(kind: str) -> str:
        return max(
            (i for i in seed.items if i.type == kind), key=lambda i: len(i.below())
        ).id

    tasks = {i.id for i in seed.items if i.type == "task"}
    doers = Counter(
        str(r["doer_party_id"]) for r in seed.rows("items") if r.get("doer_party_id")
    )
    places = Counter(str(r["place_id"]) for r in seed.rows("item_places"))
    return {
        "project": biggest("project"),
        "decision": biggest("decision"),
        "record": per_item.most_common(1)[0][0],
        "task": next(i for i, _ in per_item.most_common() if i in tasks),
        "party": doers.most_common(1)[0][0],
        "place": places.most_common(1)[0][0],
    }


async def run_bench(
    database_url: str, *, items: int, changes: int, runs: int, seed: int
) -> dict[str, Any]:
    """Seed the empty database at ``database_url`` and time each read ``runs``
    times. Refuse a pooled (production) endpoint and a database with tables."""
    if "-pooler" in database_url:
        raise BenchError("The URL names a pooled Neon endpoint; use a scratch database")
    os.environ["DATABASE__URL"] = database_url
    get_settings.cache_clear()
    get_login_limiter.cache_clear()
    reset_engine_cache()
    await _require_empty()
    settings = get_settings()
    app = create_app()
    base_url = f"http://{settings.canonical_host or 'bench'}"
    transport = ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=transport, base_url=base_url) as client,
    ):
        persons, session = await _signed_up(client)
        cookie = {"Cookie": f"{settings.auth.cookie_name}={session}"}
        client.cookies.clear()
        readers = {
            "person": cookie,
            "sync": await _token(client, cookie, "sync"),
            "agent": await _token(
                client, cookie, "agent-read", for_person_id=persons["Alice"]
            ),
        }
        began = time.perf_counter()
        built = build_seed(
            persons["Alice"], persons["Bob"], items=items, changes=changes, seed=seed
        )
        counts = await insert_seed(built)
        seeded = time.perf_counter() - began
        targets = _targets(built)
        event.listen(Engine, "before_cursor_execute", _count)
        try:
            timed = [
                await _time(client, read, readers[read.reader], targets, runs)
                for read in READS
            ]
        finally:
            event.remove(Engine, "before_cursor_execute", _count)
    return {
        "taken_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "via": "in-process ASGI client (httpx ASGITransport), the app's own lifespan",
        "seed": {"seed": seed, "seconds": round(seeded, 1), "rows": counts},
        "runs": runs,
        "reads": timed,
    }


def _cell(read: dict[str, Any] | None, key: str) -> str:
    if read is None:
        return "-"
    return "gone" if key not in read else f"{read[key]:g}"


def table(result: dict[str, Any]) -> str:
    """The reads as a table: median and p95 in ms, SQL statements, and KB."""
    lines = [f"{'read':<18} {'median ms':>10} {'p95 ms':>8} {'SQL':>6} {'KB':>8}"]
    for read in result["reads"]:
        kb = f"{read['bytes'] / 1024:.0f}" if "bytes" in read else "-"
        lines.append(
            f"{read['name']:<18} {_cell(read, 'median_ms'):>10}"
            f" {_cell(read, 'p95_ms'):>8} {_cell(read, 'statements'):>6} {kb:>8}"
        )
    rows = result["seed"]["rows"]
    lines.append(
        f"{rows['items']} items, {rows['changes']} changes; {result['runs']} runs each"
    )
    return "\n".join(lines)


def compare(before: dict[str, Any], after: dict[str, Any]) -> str:
    """Two results side by side, by read name: median, p95, and SQL statements."""
    old = {r["name"]: r for r in before["reads"]}
    new = {r["name"]: r for r in after["reads"]}
    names = [*old, *(n for n in new if n not in old)]
    head = ("median ms", "p95 ms", "SQL")
    lines = [
        f"{'read':<18}"
        + "".join(f" {h + ' before':>16} {h + ' after':>15}" for h in head)
    ]
    for name in names:
        cells = "".join(
            f" {_cell(old.get(name), key):>16} {_cell(new.get(name), key):>15}"
            for key in ("median_ms", "p95_ms", "statements")
        )
        lines.append(f"{name:<18}{cells}")
    return "\n".join(lines)


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return value


def _asyncpg_url(url: str) -> str:
    """The URL with the asyncpg driver, whichever PostgreSQL scheme it was given."""
    scheme, sep, rest = url.partition("://")
    if not sep or scheme not in {"postgres", "postgresql", "postgresql+psycopg"}:
        return url
    return f"postgresql+asyncpg://{rest}"


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed Home at scale and time its reads."
    )
    parser.add_argument("--database-url", required=True, help="a fresh, empty database")
    parser.add_argument("--items", type=_positive, default=600)
    parser.add_argument("--changes", type=int, default=20_000)
    parser.add_argument(
        "--runs", type=_positive, default=20, help="timed runs per read"
    )
    parser.add_argument("--seed", type=int, default=1201)
    parser.add_argument("--out", type=Path, help="write the results here as JSON")
    parser.add_argument("--compare", type=Path, help="an earlier --out file")
    args = parser.parse_args()
    os.environ.setdefault("LOGGING__LEVEL", "WARNING")
    try:
        result = asyncio.run(
            run_bench(
                _asyncpg_url(args.database_url),
                items=args.items,
                changes=args.changes,
                runs=args.runs,
                seed=args.seed,
            )
        )
    except BenchError as e:
        sys.exit(f"bench_home: {e}")
    print(table(result))
    if args.out:
        args.out.write_text(json.dumps(result, indent=2) + "\n")
    if args.compare:
        print()
        print(compare(json.loads(args.compare.read_text()), result))


if __name__ == "__main__":
    main()
