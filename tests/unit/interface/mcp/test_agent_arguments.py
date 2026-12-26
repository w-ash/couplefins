"""Every agent tool call is checked against its tool's schema before anything runs, and
refused as the ext routes refuse a body: VALIDATION_ERROR, each field by its path."""

import json
from typing import Any

import pytest

from src.interface.mcp.agent_tools import AGENT_TOOLS
from src.interface.mcp.wire import call
from tests.fixtures.factories import ALICE
from tests.fixtures.fake_llm_client import make_tool_context

TOOLS = {t.name: t for t in AGENT_TOOLS}
PRIORITY = {"kind": "update_item", "item": "W-1", "priority": "must"}


async def _refusal(tool: str, arguments: dict[str, Any]) -> dict[str, str]:
    """The refusal of a call, run with no token and no database to reach."""
    said = {"why": "w", "dry_run": False}
    if tool != "file_capture":
        said["source"] = "s"

    async def run() -> object:
        return await TOOLS[tool].run(
            {**said, **arguments},
            None,  # type: ignore[arg-type]
            make_tool_context(ALICE, [ALICE]),
        )

    result = await call(tool, run)
    assert result.is_error
    return json.loads(result.content[0].text)["error"]


@pytest.mark.parametrize(
    ("tool", "arguments", "message"),
    [
        ("update_item", {"item": "W-1", "changes": {"asked_on": 5}}, "changes.asked_on"),
        ("update_item", {"item": "W-1", "changes": {"lead_time_days": "three"}},
         "changes.lead_time_days"),
        ("update_item", {"item": "W-1", "changes": {"lead_time_days": 3651}},
         "changes.lead_time_days"),
        ("add_item",
         {"type": "task", "title": "x", "fields": {"lead_time_days": 3651}},
         "fields.lead_time_days"),
        ("update_item", {"item": "W-1", "changes": {"status": 7}}, "changes.status"),
        # A field items no longer have.
        ("update_item", {"item": "W-1", "changes": {"miss_cost": "a late fee"}},
         "changes.miss_cost"),
        ("update_item", {"item": "W-1", "changes": {"shared_with": "everyone"}},
         "changes.shared_with"),
        ("update_item", {"item": "W-1", "changes": {"parent_id": "W-1"}},
         "changes.parent_id"),
        ("update_item", {"item": "W-1", "changes": {}},
         "changes names at least one field"),
        ("update_item", {"item": "W-1", "changes": {"title": "x"}, "foo": 1}, "foo"),
        ("update_item",
         {"item": "W-1", "changes": {"status": "done"}, "agent_label": "a" * 41},
         "agent_label"),
        ("update_item",
         {"item": "W-1", "changes": {"status": "done"}, "agent_label": 7},
         "agent_label"),
        ("update_item",
         {"item": "W-1", "changes": {"status": "done"}, "agent_label": "who/what"},
         "agent_label"),
        ("add_item", {"type": "task"}, "title"),
        ("set_item_date", {"item": "W-1", "kind": "start", "value": "next week"},
         "value"),
        ("add_blocker", {"blocker": "W-1"}, "item"),
        ("end_blocker", {"item": "W-1"}, "blocker"),
        ("file_capture", {"capture": "not an id"}, "capture"),
        ("set_party", {"name": "X"}, "needs kind"),
        ("set_party", {"name": "X", "kind": "boss"}, "kind"),
        ("set_party", {"name": "X", "kind": "firm", "trade": "t\nu"}, "trade"),
        ("set_party", {"name": "X", "kind": "firm", "person_id": "x"}, "person_id"),
        ("set_place", {}, "needs name"),
        ("set_place", {"place": "Attic"}, "at least one field"),
        ("set_place", {"place": "Attic", "name": None}, "cannot be null"),
        ("set_place", {"name": "Attic", "area_key": "a\nb"}, "area_key"),
        ("set_place", {"name": "   "}, "name"),
        ("set_place", {"name": "A\nB"}, "name"),
        ("set_place", {"name": "A", "other_names": ["x\nKitchen"]}, "other_names.0"),
        ("set_place", {"name": "A", "other_names": [" "]}, "other_names.0"),
        ("set_place", {"place": " "}, "place"),
        ("add_item_place", {"item": "W-1"}, "place"),
    ],
)  # fmt: skip
async def test_a_bad_argument_is_refused_by_its_path(
    tool: str, arguments: dict[str, Any], message: str
) -> None:
    error = await _refusal(tool, arguments)
    assert error["code"] == "VALIDATION_ERROR"
    assert message in error["message"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"kind": "set_item_date", "item": "W-1", "kind_": "start"}, "kind"),
        ({"kind": "add_blocker", "item": "W-1", "blocker": "W-2"}, "kind"),
        ({"kind": "update_item", "item": "W-1", "title": "New"}, "title"),
        ({"kind": "update_item", "item": "W-1", "status": "done"}, "status"),
        ({"kind": "update_item", "item": "W-1", "owner_person_id": None},
         "owner_person_id"),
        ({"kind": "update_item", "item": "W-1"}, "phase, priority, or position"),
        ({"kind": "move_item", "item": "W-1"}, "type"),
    ],
)  # fmt: skip
async def test_a_batch_takes_only_its_own_kinds_and_fields(
    change: dict[str, Any], message: str
) -> None:
    error = await _refusal("apply_batch", {"changes": [PRIORITY, change]})
    assert error["code"] == "VALIDATION_ERROR"
    assert message in error["message"]
