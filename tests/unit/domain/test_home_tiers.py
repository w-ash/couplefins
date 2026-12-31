"""The status moves a plain write makes, one table for people and agents."""

import pytest

from src.domain.entities.home import ItemStatus, ItemType
from src.domain.home_tiers import may_move, status_refusal


@pytest.mark.parametrize(
    ("item_type", "old", "new", "allowed"),
    [
        ("task", "open", "on_hold", True),
        ("task", "on_hold", "done", True),
        ("task", "open", "dropped", True),
        ("task", "proposed", "open", True),
        ("task", "proposed", "dropped", True),
        ("task", "open", "proposed", True),
        ("task", "dropped", "open", True),
        ("task", "done", "open", True),
        ("project", None, "open", True),
        ("decision", None, "on_hold", True),
        ("decision", None, "proposed", True),
        ("task", "open", "open", True),
        ("task", "open", "status-7", False),
        ("decision", None, "final", False),
        ("decision", "final", "open", False),
        ("decision", "decided", "open", False),
        ("decision", "open", "done", False),
        ("option", "open", "done", False),
        ("task", "merged", "open", False),
        ("task", "open", "merged", False),
        ("task", None, "done", False),
    ],
)
def test_may_move(
    item_type: ItemType, old: ItemStatus | None, new: str, allowed: bool
) -> None:
    assert may_move(item_type, old, new) is allowed


def test_a_refusal_names_the_way_to_do_it() -> None:
    assert "Reopen" in status_refusal("decision", "final", "open")
    assert "reopen_decision" in status_refusal("decision", "decided", "dropped")
    assert "Choose" in status_refusal("decision", "open", "decided")
    assert "merged" in status_refusal("task", "merged", "open")
    assert "starts" in status_refusal("task", None, "done")
