"""Generated import batches the size of the real one, and a count of the SQL they send.

A batch has invented titles and Alice and Bob as owners: projects with tasks, and
decisions with options (some decided, by Alice or by a decider not recorded); parties,
places, links, dates, former IDs, and several dated changes per decision. ``scale`` multiplies every count; ``prefix`` keeps the keys and
former IDs of two batches apart.
"""

from collections import Counter
from collections.abc import Generator
from contextlib import contextmanager
from datetime import date, timedelta
import re
from typing import Any

from attrs import define
from sqlalchemy import event
from sqlalchemy.engine import Connection

from src.domain.entities.work import NOT_RECORDED
from src.infrastructure.persistence.database.db_connection import _get_engine


@define(frozen=True, slots=True, kw_only=True)
class Shape:
    """How many records of each kind a batch has. Each decision has three options."""

    projects: int
    tasks: int
    decisions: int
    parties: int
    places: int
    links: int
    changes: int

    @property
    def items(self) -> int:
        return self.projects + self.tasks + self.decisions * (1 + _OPTIONS)


_OPTIONS = 3
# The batch the importer was planned for: 300 items, 94 parties, 228 links.
PLANNED = Shape(
    projects=20, tasks=180, decisions=25, parties=94, places=20, links=228, changes=100
)
# The batch the cutover rehearsal sent: 293 items, 97 parties, 55 links, 78 changes.
REHEARSED = Shape(
    projects=20, tasks=173, decisions=25, parties=97, places=20, links=55, changes=78
)

_DAY0 = date(2026, 3, 2)
_KINDS = ("firm", "person", "agency", "group", "other")


def _day(n: int) -> str:
    return (_DAY0 + timedelta(days=n % 300)).isoformat()


def big_batch(  # ruff: ignore[too-many-locals] (one record kind per block)
    alice_id: str,
    bob_id: str,
    *,
    shape: Shape = PLANNED,
    scale: int = 1,
    prefix: str = "A",
) -> dict[str, Any]:
    """A batch of ``shape`` times ``scale``."""
    owners = (alice_id, bob_id)
    party_count, place_count = shape.parties * scale, shape.places * scale
    parties = [
        {
            "key": f"{prefix}P{n}",
            "name": f"Party {prefix}{n}",
            "kind": _KINDS[n % len(_KINDS)],
            **({"member_of": f"{prefix}P{n - n % 10}"} if n % 10 else {}),
            **({"trade": "Carpentry"} if n % 3 == 0 else {}),
        }
        for n in range(party_count)
    ]
    places = [
        {
            "key": f"{prefix}L{n}",
            "name": f"Room {prefix}{n}",
            **({"part_of": f"{prefix}L{n - n % 5}"} if n % 5 else {}),
            **({"area_key": f"area-{n}"} if n % 5 == 0 else {}),
        }
        for n in range(place_count)
    ]
    items: list[dict[str, Any]] = []
    tasks: list[tuple[int, str]] = []
    former = iter(range(10**6))

    def add(record: dict[str, Any]) -> None:
        n = next(former)
        ids = [f"{prefix}-OLD-{n}"] + ([f"{prefix}-OLD-{n}b"] if n % 7 == 0 else [])
        items.append({**record, "former_ids": ids})

    projects, task_count = shape.projects * scale, shape.tasks * scale
    for j in range(projects):
        project = f"{prefix}J{j}"
        add({
            "key": project,
            "type": "project",
            "title": f"Project {j}",
            "status": "Open" if j % 4 else "proposed",
            "owner_person_id": owners[j % 2],
            "area_key": f"area-{j % 5}",
        })
        for n in range(j * task_count // projects, (j + 1) * task_count // projects):
            key = f"{prefix}T{n}"
            waiting = n % 6 == 0
            add({
                "key": key,
                "type": "task",
                "title": f"Task {n} of project {j}",
                "status": ("open", "done", "on_hold", "open")[n % 4],
                "parent": project,
                "doer": f"{prefix}P{n % party_count}",
                **(
                    {"waiting_on": f"{prefix}P{(n + 1) % 50}", "asked_on": _day(n)}
                    if waiting
                    else {}
                ),
                **({"target": _day(n + 30)} if n % 3 == 0 else {}),
                "notes": f"Notes on task {n}" if n % 2 else "",
                "places": [f"{prefix}L{k % place_count}" for k in (n, n + 7)][
                    : 1 + n % 2
                ],
                "dates": [
                    {"kind": "start", "value": _day(n), "source": "email"},
                    *(
                        [{"kind": "finish", "value": _day(n + 14), "source": "call"}]
                        if n % 2
                        else []
                    ),
                ],
            })
            tasks.append((j, key))
    decisions = shape.decisions * scale
    for d in range(decisions):
        decision = f"{prefix}D{d}"
        options = [f"{prefix}O{d}x{o}" for o in range(_OPTIONS)]
        decided = d % 3 == 0
        firm = d % 5 == 1
        add({
            "key": decision,
            "type": "decision",
            "title": f"Decision {d}",
            "status": "decided" if decided else ("open", "On hold")[d % 2],
            "parent": f"{prefix}J{d % projects}",
            "owner_person_id": owners[d % 2],
            **({"decided_by": owners[0] if d % 2 else NOT_RECORDED} if decided else {}),
            **(
                {
                    "firm_due": _day(d + 60),
                    "firm_due_set_by": f"{prefix}P{d}",
                    "miss_cost": "A month's delay",
                    "fallback": options[-1],
                }
                if firm
                else {}
            ),
        })
        for o, option in enumerate(options):
            add({
                "key": option,
                "type": "option",
                "title": f"Option {o} for decision {d}",
                "status": ("decided" if o == 0 else "dropped") if decided else "open",
                "parent": decision,
            })
    links = _links(tasks, shape.links * scale)
    per_decision, more = divmod(shape.changes * scale, decisions)
    changes = [
        {
            "item": f"{prefix}D{d}",
            "at": _day(d + c),
            "field": ("status", "outcome", "notes", "status")[c % 4],
            "old_value": None if c == 0 else f"value {c - 1}",
            "new_value": f"value {c}",
            "why": f"Step {c} of decision {d}",
            "source": "old record",
        }
        for d in range(decisions)
        for c in range(per_decision + (d < more))
    ]
    return {
        "parties": parties,
        "places": places,
        "items": items,
        "links": links,
        "changes": changes,
    }


def _links(tasks: list[tuple[int, str]], count: int) -> list[dict[str, str]]:
    """``count`` links, each blocker in an earlier project than its item, so no loop."""
    pairs: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    step = 1
    while len(pairs) < count:
        for i, (project, item) in enumerate(tasks):
            blocker_project, blocker = tasks[(i * 7 + step) % len(tasks)]
            if blocker_project < project and (item, blocker) not in seen:
                seen.add((item, blocker))
                pairs.append({"item": item, "blocker": blocker})
                if len(pairs) == count:
                    break
        step += 1
    return pairs


_TABLE = re.compile(r"\b(?:FROM|INTO|UPDATE)\s+(\w+)", re.IGNORECASE)


def statement_kind(sql: str) -> str:
    """A statement as its verb and first table, as ``INSERT work_items``."""
    verb = sql.lstrip().split(None, 1)[0].upper()
    found = _TABLE.search(sql)
    return f"{verb} {found.group(1) if found else '-'}"


@contextmanager
def counted_statements() -> Generator[list[str]]:
    """Every SQL statement the app's engine sends while the block runs."""
    sent: list[str] = []

    def before(
        conn: Connection,
        cursor: object,
        statement: str,
        parameters: object,
        context: object,
        executemany: bool,
    ) -> None:
        del conn, cursor, parameters, context, executemany
        sent.append(statement)

    engine = _get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", before)
    try:
        yield sent
    finally:
        event.remove(engine, "before_cursor_execute", before)


def by_kind(sent: list[str]) -> Generator[tuple[str, int]]:
    """The statements counted per verb and table, most first."""
    yield from Counter(statement_kind(s) for s in sent).most_common()
