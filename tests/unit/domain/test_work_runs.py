"""Agent runs: which writes one agent made together, and when a run folds."""

from collections.abc import Sequence
from datetime import timedelta
from uuid import uuid4

from attrs import evolve

from src.domain.entities.work import TrackerChange, by_write
from src.domain.work_runs import FOLD_AT, RUN_GAP, AgentRun, agent_runs, folded_runs
from tests.fixtures.factories import (
    make_agent_change,
    make_agent_changes,
)


def folded(changes: Sequence[TrackerChange]) -> list[AgentRun]:
    return folded_runs(by_write(changes), agent_runs(changes))


def test_one_batch_is_one_run_that_folds() -> None:
    batch = [make_agent_change() for _ in range(40)]
    [run] = folded(batch)
    assert len(run.writes) == 40
    assert run.why == "Sort the tracker into phases"


def test_one_token_spaced_within_the_gap_is_one_run() -> None:
    writes = make_agent_changes(FOLD_AT, RUN_GAP)
    [run] = folded(writes)
    assert run.at == writes[-1].at
    assert run.key.start == writes[0].at


def test_a_gap_longer_than_the_gap_starts_a_new_run() -> None:
    first = make_agent_changes(FOLD_AT, timedelta(minutes=1))
    second = make_agent_changes(FOLD_AT, timedelta(minutes=1))
    second = [evolve(c, at=c.at + RUN_GAP + timedelta(minutes=20)) for c in second]
    runs = folded(first + second)
    assert [len(r.writes) for r in runs] == [FOLD_AT, FOLD_AT]
    assert runs[0].at > runs[1].at


def test_two_tokens_interleaved_are_two_runs() -> None:
    planner = make_agent_changes(FOLD_AT, timedelta(minutes=2))
    checker = [
        evolve(c, at=c.at + timedelta(minutes=1), token_name="checker")
        for c in make_agent_changes(FOLD_AT, timedelta(minutes=2))
    ]
    runs = folded(planner + checker)
    assert sorted(r.key.token_name or "" for r in runs) == ["checker", "planner"]
    assert all(len(r.writes) == FOLD_AT for r in runs)


def test_a_small_run_does_not_fold() -> None:
    assert folded(make_agent_changes(FOLD_AT - 1, timedelta(minutes=1))) == []


def test_a_run_with_mixed_reasons_is_named_by_its_token() -> None:
    writes = make_agent_changes(FOLD_AT, timedelta(minutes=1))
    writes[3] = evolve(writes[3], why="Merge a duplicate")
    [run] = folded(writes)
    assert run.why is None


def test_a_persons_changes_are_in_no_run() -> None:
    people = make_agent_changes(
        FOLD_AT * 2,
        timedelta(seconds=1),
        actor_kind="person",
        person_id=uuid4(),
        token_name=None,
        source=None,
    )
    assert agent_runs(people) == {}
    assert folded(people) == []
