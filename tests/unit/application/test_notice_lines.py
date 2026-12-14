"""A notice line shows a title on one line."""

from datetime import timedelta

from attrs import evolve

from src.application.use_cases.work.first_view import (
    ONE_LINE,
    agent_line,
    one_line,
    run_line,
)
from src.domain.entities.work import TrackerChange, by_write
from src.domain.work_runs import FOLD_AT, AgentRun, agent_runs, folded_runs
from tests.fixtures.factories import (
    AGENT_NIGHT,
    make_agent_change,
    make_agent_changes,
)


def _folded(changes: list[TrackerChange]) -> list[AgentRun]:
    return folded_runs(by_write(changes), agent_runs(changes))


def test_a_short_title_stays_whole() -> None:
    assert one_line("Buy posts") == "Buy posts"


def test_a_long_title_is_cut_at_a_word() -> None:
    title = "Do the move-out checklist before the walk-through: clean each room"
    assert (
        one_line(title) == "Do the move-out checklist before the walk-through: clean…"
    )


def test_a_title_with_no_space_is_cut_at_the_limit() -> None:
    assert one_line("x" * 70) == "x" * ONE_LINE + "…"


def test_a_runs_line_names_its_reason_and_count() -> None:
    [run] = _folded([make_agent_change() for _ in range(40)])
    assert run_line(run) == "Sort the tracker into phases · 40 changes by planner"


def test_a_run_with_mixed_reasons_is_named_by_its_token() -> None:
    writes = make_agent_changes(FOLD_AT, timedelta(minutes=1))
    writes[3] = evolve(writes[3], why="Merge a duplicate")
    [run] = _folded(writes)
    assert run_line(run) == f"planner made {FOLD_AT} changes"


def test_a_long_reason_is_cut_to_one_line() -> None:
    why = "Sort the tracker into phases, merging the duplicates found in the old lists"
    [run] = _folded([make_agent_change(why=why) for _ in range(FOLD_AT)])
    assert run_line(run) == (
        "Sort the tracker into phases, merging the duplicates found…"
        " · 10 changes by planner"
    )


class TestAgentLine:
    def test_none_when_nothing_to_review(self) -> None:
        assert agent_line([], {}) is None

    def test_a_count_when_no_run_folds(self) -> None:
        writes = make_agent_changes(3, timedelta(hours=1))
        assert (
            agent_line(by_write(writes), agent_runs(writes))
            == "3 agent changes on your items"
        )

    def test_a_folded_run_is_named_and_the_rest_counted(self) -> None:
        run = [make_agent_change() for _ in range(30)]
        others = make_agent_changes(2, timedelta(hours=2), why="Filed a capture")
        others = [evolve(c, at=c.at + timedelta(days=1)) for c in others]
        changes = run + others
        assert agent_line(by_write(changes), agent_runs(changes)) == (
            "Agent changes on your items: Sort the tracker into phases · 30 changes"
            " by planner; and 2 more"
        )

    def test_runs_past_three_count_as_one_each(self) -> None:
        changes = [
            make_agent_change(at=AGENT_NIGHT + timedelta(days=day))
            for day in range(5)
            for _ in range(FOLD_AT)
        ]
        line = agent_line(by_write(changes), agent_runs(changes))
        assert line is not None
        assert line.count(f"{FOLD_AT} changes by planner") == 3
        assert line.endswith("; and 2 more")
