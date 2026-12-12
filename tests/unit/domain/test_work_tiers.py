"""The status moves a plain write makes, by writer and type."""

import pytest

from src.domain.entities.work import ItemStatus, ItemType
from src.domain.work_tiers import (
    Tier,
    Writer,
    agent_new_status,
    status_refusal,
    status_tier,
)


@pytest.mark.parametrize(
    ("writer", "item_type", "old", "new", "tier"),
    [
        ("agent", "task", "open", "on_hold", "apply"),
        ("agent", "task", "on_hold", "done", "apply"),
        ("agent", "task", "open", "dropped", "hold"),
        ("agent", "task", "proposed", "open", "refuse"),
        ("agent", "task", "dropped", "open", "refuse"),
        ("agent", "task", "done", "open", "refuse"),
        ("agent", "decision", "final", "open", "refuse"),
        ("agent", "decision", "open", "done", "refuse"),
        ("agent", "task", None, "open", "apply"),
        ("agent", "project", None, "open", "hold"),
        ("agent", "decision", None, "proposed", "apply"),
        ("agent", "task", "open", "status-7", "refuse"),
        ("person", "task", "proposed", "open", "apply"),
        ("person", "task", "dropped", "open", "apply"),
        ("person", "project", None, "open", "apply"),
        ("person", "decision", None, "final", "refuse"),
        ("person", "decision", "decided", "open", "refuse"),
        ("person", "decision", "open", "done", "refuse"),
        ("person", "task", "merged", "open", "refuse"),
        ("person", "task", "open", "merged", "refuse"),
        ("person", "task", "open", "open", "apply"),
    ],
)
def test_status_tier(
    writer: Writer, item_type: ItemType, old: ItemStatus | None, new: str, tier: Tier
) -> None:
    assert status_tier(writer, item_type, old, new) == tier


def test_a_refusal_names_the_way_to_do_it() -> None:
    assert "Reopen" in status_refusal("decision", "final", "open")
    assert "Choose" in status_refusal("decision", "open", "decided")
    assert "owner's yes or no" in status_refusal("task", "proposed", "open")


@pytest.mark.parametrize(
    ("item_type", "fields", "proposed", "status"),
    [
        ("task", (), False, "open"),
        ("task", ("lead_time_days", "doer_party_id"), False, "open"),
        ("task", ("target",), False, "proposed"),
        ("task", ("owner_person_id",), False, "proposed"),
        ("task", (), True, "proposed"),
        ("project", (), False, "proposed"),
    ],
)
def test_an_agents_new_item_lands_proposed_when_any_part_is_held(
    item_type: ItemType, fields: tuple[str, ...], proposed: bool, status: str
) -> None:
    assert agent_new_status(item_type, fields, proposed) == status
