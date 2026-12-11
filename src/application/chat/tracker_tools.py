"""Work tracker tools: Ask chat reads the tracker and proposes changes with its
confirmation card. The same reads serve the remote MCP endpoint for agents.

Chat writes record channel ``chat`` as the person confirming. These tools stay off the
stdio MCP server, which acts as one named person (``src/interface/mcp/exposure.py``).
"""

from collections.abc import Sequence
from datetime import date
from typing import Final, cast
from uuid import UUID

from src.application.chat.pending_actions import PendingAction, propose
from src.application.chat.protocols import ToolContext
from src.application.chat.user_data import UserData, mark, wrap, wrap_for_model
from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.work.items import (
    CreateItemCommand,
    create_item,
    update_item,
)
from src.application.use_cases.work.reads import (
    TrackerRead,
    find_item,
    read_tracker,
    record_history,
)
from src.domain.entities.person import Person
from src.domain.entities.work import (
    ITEM_STATUSES,
    ITEM_TYPES,
    ItemType,
    WorkItem,
    format_ref,
)
from src.domain.exceptions import ToolExecutionError

_ITEM_PROP: Final = {
    "type": "string",
    "description": "The item's ref (W-12) or a former ID from the old tracker.",
}
_WHY_PROP: Final = {
    "type": "string",
    "description": "Why the change is made, in plain words.",
}
LIST_LIMIT: Final = 60

SEARCH_WORK_SCHEMA: dict[str, object] = {
    "name": "search_work",
    "description": (
        "List work tracker items (projects, tasks, decisions, options) with their "
        "computed state. Filter by text, type, state, or open only. Each item names "
        "its ref (W-12), which other work tools take."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "query": {"type": "string", "description": "Words in the title or notes."},
            "type": {"type": "string", "enum": list(ITEM_TYPES)},
            "state": {"type": "string", "description": "A computed state, e.g. late."},
            "open_only": {"type": "boolean", "description": "Default true."},
        },
        "required": [],
    },
}

GET_WORK_ITEM_SCHEMA: dict[str, object] = {
    "name": "get_work_item",
    "description": (
        "One work item in full: fields, computed state and flags, dates with their "
        "sources, blockers, places, items under it, and its change history."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {"item": _ITEM_PROP},
        "required": ["item"],
    },
}

_UPDATABLE_FIELDS: Final = ("title", "status", "notes", "target", "owner")

UPDATE_WORK_ITEM_SCHEMA: dict[str, object] = {
    "name": "update_work_item",
    "description": (
        "Propose a change to a work item: title, status, notes, target date, or the "
        "owner of a project or decision. Returns a pending confirmation; nothing "
        "changes until the user confirms. A decision's choice is made on its page."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "item": _ITEM_PROP,
            "title": {"type": "string"},
            "status": {
                "type": "string",
                "enum": [
                    s for s in ITEM_STATUSES if s not in {"decided", "final", "merged"}
                ],
            },
            "notes": {"type": "string"},
            "target": {
                "type": "string",
                "description": "YYYY-MM-DD, or empty to clear.",
            },
            "owner": {"type": "string", "description": "A person's name."},
            "why": _WHY_PROP,
        },
        "required": ["item", "why"],
    },
}

ADD_WORK_ITEM_SCHEMA: dict[str, object] = {
    "name": "add_work_item",
    "description": (
        "Propose a new work item: a project (no parent), or a task, decision, or "
        "option under a parent item. Returns a pending confirmation."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "type": {"type": "string", "enum": list(ITEM_TYPES)},
            "title": {"type": "string"},
            "parent": {
                **_ITEM_PROP,
                "description": "The parent's ref; none for a project.",
            },
            "owner": {
                "type": "string",
                "description": "Owner of a project or decision.",
            },
            "why": _WHY_PROP,
        },
        "required": ["type", "title", "why"],
    },
}


def _person_name(persons: Sequence[Person], person_id: UUID | None) -> str | None:
    return next((p.name for p in persons if p.id == person_id), None)


def _person(persons: Sequence[Person], name: str) -> Person:
    found = next((p for p in persons if p.name.lower() == name.strip().lower()), None)
    if found is None:
        raise ToolExecutionError(f"No person named {name}")
    return found


async def find_work_item(key: object) -> WorkItem:
    """The item a ref, former ID, or id names."""
    return await execute_use_case(find_item, str(key))


def item_summary(
    read: TrackerRead, item: WorkItem, persons: Sequence[Person]
) -> dict[str, object]:
    view = read.views[item.id]
    parent = read.items.get(item.parent_id) if item.parent_id else None
    return {
        "ref": format_ref(item.ref),
        "type": item.type,
        "title": UserData(item.title),
        "status": item.status,
        "state": view.state,
        "flags": list(view.flags),
        "parent": UserData(f"{format_ref(parent.ref)} {parent.title}")
        if parent
        else None,
        "owner": _person_name(persons, item.owner_person_id),
        "target": item.target.isoformat() if item.target else None,
        "firm_due": item.firm_due.isoformat() if item.firm_due else None,
        "former_ids": [UserData(f) for f in read.former_ids.get(item.id, [])],
    }


async def handle_search_work(
    tool_input: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    read = await execute_use_case(read_tracker)
    query = str(tool_input.get("query") or "").lower()
    wanted_type = tool_input.get("type")
    wanted_state = tool_input.get("state")
    open_only = tool_input.get("open_only", True) is not False
    rows = [
        item_summary(read, i, ctx.persons)
        for i in read.items.values()
        if (not open_only or not i.is_closed)
        and (wanted_type is None or i.type == wanted_type)
        and (wanted_state is None or read.views[i.id].state == wanted_state)
        and (not query or query in i.title.lower() or query in i.notes.lower())
    ]
    return {
        "count": len(rows),
        "items": rows[:LIST_LIMIT],
        "truncated": len(rows) > LIST_LIMIT,
    }


async def handle_get_work_item(
    tool_input: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    item = await find_work_item(tool_input["item"])
    read = await execute_use_case(read_tracker)
    history = await execute_use_case(record_history, item.id)
    view = read.views[item.id]
    blockers = [read.items[x.blocker_id] for x in read.links if x.item_id == item.id]
    return {
        **item_summary(read, item, ctx.persons),
        "notes": UserData(item.notes),
        "health": view.health,
        "decide_by": view.decide_by.isoformat() if view.decide_by else None,
        "dates": {
            d.kind: {
                "value": d.value and d.value.isoformat(),
                "source": UserData(d.source),
            }
            for d in read.dates
            if d.item_id == item.id
        },
        "blocked_by": [UserData(f"{format_ref(b.ref)} {b.title}") for b in blockers],
        "under": [
            UserData(f"{format_ref(c.ref)} {c.title} ({read.views[c.id].state})")
            for c in read.tracker.children(item.id)
        ],
        "places": [
            UserData(read.places[p.place_id].name)
            for p in read.item_places
            if p.item_id == item.id
        ],
        "history": [
            {
                "at": c.at.isoformat(),
                "field": c.field,
                "old": mark(c.old_value),
                "new": mark(c.new_value),
                "why": UserData(c.why),
                "by": UserData(c.author(_person_name(ctx.persons, c.person_id))),
            }
            for c in history[:20]
        ],
    }


def _write_ctx(user: Person, why: str) -> WriteContext:
    return WriteContext(actor=Actor.person(user.id, channel="chat"), why=why)


async def handle_update_work_item(
    tool_input: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    item = await find_work_item(tool_input["item"])
    changes: dict[str, object] = {}
    shown: dict[str, object] = {}
    for name in _UPDATABLE_FIELDS:
        if name not in tool_input:
            continue
        value = str(tool_input[name])
        if name == "owner":
            owner = _person(ctx.persons, value)
            changes["owner_person_id"] = owner.id
            shown[name] = owner.name
        elif name == "target":
            changes[name] = date.fromisoformat(value) if value else None
            shown[name] = value or None
        else:
            changes[name] = value
            shown[name] = UserData(value) if name in {"title", "notes"} else value
    if not changes:
        raise ToolExecutionError("Name at least one field to change")
    why = str(tool_input["why"])
    write = _write_ctx(ctx.current_user, why)

    async def commit() -> dict[str, object]:
        done = await execute_use_case(update_item, write, item.id, changes)
        return {"ref": format_ref(done.ref)}

    summary = ", ".join(f"{k} to {wrap_for_model(v)}" for k, v in shown.items())
    return propose(
        ctx.current_user,
        tool_input,
        f"Change {format_ref(item.ref)} {wrap(item.title)}: {summary}",
        {
            "item": UserData(f"{format_ref(item.ref)} {item.title}"),
            "changes": shown,
            "why": UserData(why),
        },
        commit,
        tool="update_work_item",
    )


async def handle_add_work_item(
    tool_input: dict[str, object], ctx: ToolContext
) -> dict[str, object]:
    parent = (
        await find_work_item(tool_input["parent"]) if tool_input.get("parent") else None
    )
    owner_name = tool_input.get("owner")
    owner = _person(ctx.persons, str(owner_name)) if owner_name else None
    item_type, title, why = (str(tool_input[k]) for k in ("type", "title", "why"))
    command = CreateItemCommand(
        type=cast(ItemType, item_type),
        title=title,
        parent_id=parent.id if parent else None,
        ctx=_write_ctx(ctx.current_user, why),
        fields={"owner_person_id": owner.id} if owner else {},
    )

    async def commit() -> dict[str, object]:
        item = await execute_use_case(create_item, command)
        return {"ref": format_ref(item.ref)}

    return propose(
        ctx.current_user,
        tool_input,
        f"Add {item_type} {wrap(title)}",
        {
            "type": item_type,
            "title": UserData(title),
            "parent": UserData(f"{format_ref(parent.ref)} {parent.title}")
            if parent
            else None,
            "owner": owner.name if owner else None,
            "why": UserData(why),
        },
        commit,
        tool="add_work_item",
    )


# Transitional: tests/integration/work confirms a chat write through these two
# names. Delete them once those tests call `PendingAction.run`.
async def exec_update_work_item(
    action: PendingAction, _user: Person
) -> dict[str, object]:
    return await action.run()


exec_add_work_item = exec_update_work_item
__all__ = ["exec_add_work_item", "exec_update_work_item"]
