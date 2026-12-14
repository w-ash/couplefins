"""Agent runs: the writes one agent made together, which a person reads as one line.

A run is one token's writes with no gap longer than ``RUN_GAP`` between one write and
the next. A write's changes all carry the time its context was made, when the request
landed (``WriteContext.at``), and every change of one ``apply_work_batch`` carries the
same time, so a batch is always one run. A run that holds at least ``FOLD_AT`` of a
reader's writes folds into one line for that reader; a smaller run keeps a line per
item. A person's changes are never in a run.
"""

from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Final
from uuid import UUID

from attrs import define

from src.domain.entities.work import TrackerChange

# An agent's writes land one tool call apart: a request, then the model's turn before
# the next. That turn takes seconds to a few minutes, so a quiet ten minutes means the
# agent stopped, and a run the next night is a new run.
RUN_GAP: Final = timedelta(minutes=10)
# The writes on a reader's items from which a run folds into one line. Under ten, the
# per-item lines are a short read and each may need the person (a few captures filed,
# a few dates set). From ten on, the run is a reorganization no one reads item by item,
# and the notice would show three of its lines and count the rest.
FOLD_AT: Final = 10


@define(frozen=True, slots=True)
class RunKey:
    """One run: its token and the time of its first write."""

    token_name: str | None
    start: datetime


@define(frozen=True, slots=True)
class AgentRun:
    """A run's writes on one reader's items, newest first. A write is one record's
    changes made together (``by_write``)."""

    key: RunKey
    writes: tuple[tuple[TrackerChange, ...], ...]

    @property
    def at(self) -> datetime:
        """The time of the run's newest write."""
        return self.writes[0][0].at

    @property
    def why(self) -> str | None:
        """The run's reason, when one reason covers every change of it."""
        whys = {c.why for write in self.writes for c in write}
        return whys.pop() if len(whys) == 1 else None

    @property
    def change_ids(self) -> frozenset[UUID]:
        return frozenset(c.id for write in self.writes for c in write)


def agent_runs(changes: Iterable[TrackerChange]) -> dict[UUID, RunKey]:
    """Each agent change's run, by the change's id. Every agent change counts, applied
    or not, since a run is when the writes landed."""
    by_token: dict[str | None, list[TrackerChange]] = {}
    for c in changes:
        if c.actor_kind == "agent":
            by_token.setdefault(c.token_name, []).append(c)
    found: dict[UUID, RunKey] = {}
    for token, made in by_token.items():
        made.sort(key=lambda c: c.at)
        key = RunKey(token, made[0].at)
        for before, c in zip([made[0], *made], made, strict=False):
            if c.at - before.at > RUN_GAP:
                key = RunKey(token, c.at)
            found[c.id] = key
    return found


def folded_runs(
    writes: Iterable[Sequence[TrackerChange]], runs: Mapping[UUID, RunKey]
) -> list[AgentRun]:
    """The runs among a reader's writes that hold at least ``FOLD_AT`` of them, newest
    first. A write in no run (a person's) is in none of them."""
    found: dict[RunKey, list[tuple[TrackerChange, ...]]] = {}
    for write in writes:
        key = runs.get(write[0].id) if write else None
        if key is not None:
            found.setdefault(key, []).append(tuple(write))
    big = [
        AgentRun(key, tuple(sorted(made, key=lambda w: w[0].at, reverse=True)))
        for key, made in found.items()
        if len(made) >= FOLD_AT
    ]
    return sorted(big, key=lambda r: r.at, reverse=True)
