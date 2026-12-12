"""A notice line shows a title on one line."""

from src.application.use_cases.work.notices import ONE_LINE, one_line


def test_a_short_title_stays_whole() -> None:
    assert one_line("Buy posts") == "Buy posts"


def test_a_long_title_is_cut_at_a_word() -> None:
    title = "Do the move-out checklist before the walk-through: clean each room"
    assert (
        one_line(title) == "Do the move-out checklist before the walk-through: clean…"
    )


def test_a_title_with_no_space_is_cut_at_the_limit() -> None:
    assert one_line("x" * 70) == "x" * ONE_LINE + "…"
