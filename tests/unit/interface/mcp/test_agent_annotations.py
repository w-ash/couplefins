"""Each agent tool's listing carries the hints a client groups it by.

claude.ai groups tools by these hints and keeps a tool's permission by its name, so
a wrong hint puts a write among the reads.
"""

import pytest

from src.interface.mcp.agent_tools import AGENT_TOOLS
from src.interface.mcp.remote import _listing

READS = {
    "search_items",
    "get_item",
    "list_captures",
    "list_phases",
    "explain_joint_paybacks",
}
ADDS = {"add_item", "add_blocker", "add_item_place", "file_capture"}
CHANGES = {
    "update_item",
    "set_item_date",
    "choose_option",
    "reopen_decision",
    "set_party",
    "merge_party",
    "set_place",
    "end_item_place",
    "end_blocker",
    "set_phase",
    "move_item",
    "apply_batch",
    "undo_batch",
    "delete_item",
}


def _hints(name: str) -> dict[str, object]:
    tool = next(t for t in AGENT_TOOLS if t.name == name)
    wire = _listing(tool).model_dump(by_alias=True, exclude_none=True)
    return wire["annotations"]


def test_every_tool_is_sorted_once() -> None:
    assert sorted(t.name for t in AGENT_TOOLS) == sorted(READS | ADDS | CHANGES)


@pytest.mark.parametrize("name", sorted(READS))
def test_a_read_is_read_only_and_not_destructive(name: str) -> None:
    hints = _hints(name)
    assert hints["readOnlyHint"] is True
    assert hints["destructiveHint"] is False


@pytest.mark.parametrize("name", sorted(ADDS))
def test_a_write_that_only_adds_is_not_destructive(name: str) -> None:
    hints = _hints(name)
    assert hints["readOnlyHint"] is False
    assert hints["destructiveHint"] is False


@pytest.mark.parametrize("name", sorted(CHANGES))
def test_a_write_that_changes_or_ends_a_record_is_destructive(name: str) -> None:
    hints = _hints(name)
    assert hints["readOnlyHint"] is False
    assert hints["destructiveHint"] is True
