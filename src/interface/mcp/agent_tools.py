"""The tracker tools agents call on the remote MCP endpoint.

Reads reuse chat's tracker reads. Every write takes ``why``, ``source``, ``expect`` (the
values the agent read), ``dry_run`` (default true), and an optional self-declared
``agent_label``, and applies, holds, or refuses each change by tier
(``src/application/use_cases/work/agent_writes.py``). A token sees only the tools its
scopes allow.
"""

from collections.abc import Awaitable, Callable, Mapping
from datetime import date
from typing import Final, cast
from uuid import UUID

from attrs import define

from src.application.chat.protocols import ToolContext
from src.application.chat.tracker_tools import (
    GET_WORK_ITEM_SCHEMA,
    SEARCH_WORK_SCHEMA,
    find_work_item,
    handle_get_work_item,
    handle_search_work,
)
from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.service_tokens.authenticate import ServicePrincipal
from src.application.use_cases.work.agent_writes import (
    AgentCreateCommand,
    AgentCreateItemUseCase,
    AgentDateCommand,
    AgentSetDateUseCase,
    AgentUpdateCommand,
    AgentUpdateItemUseCase,
)
from src.application.use_cases.work.held import parse_field
from src.application.use_cases.work.items import UPDATABLE
from src.application.use_cases.work.links import AddLinkCommand, AddLinkUseCase
from src.domain.entities.work import (
    AGENT_LABEL_MAX,
    DATE_KINDS,
    ITEM_TYPES,
    check_agent_label,
    format_ref,
)
from src.domain.exceptions import ToolExecutionError
from src.infrastructure.events.event_bus import event_bus

READ: Final = "tracker:read"
WRITE: Final = "tracker:write"

_ITEM: Final = {
    "type": "string",
    "description": "The item's ref (W-12) or a former ID.",
}
_WRITE_PROPS: Final[dict[str, object]] = {
    "why": {"type": "string", "description": "Why the change is made."},
    "source": {
        "type": "string",
        "description": (
            "What shows it: a message, booking, invoice, or ledger row (its id). "
            "Marking work done needs a source that shows the work done."
        ),
    },
    "dry_run": {
        "type": "boolean",
        "description": "Default true: report what would apply, be held, or be refused.",
    },
    "agent_label": {
        "type": "string",
        "maxLength": AGENT_LABEL_MAX,
        "description": (
            "Optional: a short name for the agent making the change, kept on it and "
            "shown beside the token's name, so agents that share a token are told "
            "apart. Self-declared: it is not checked and proves nothing about who "
            f"wrote. 1-{AGENT_LABEL_MAX} letters, digits, spaces, dots, dashes, or "
            "underscores."
        ),
    },
}

UPDATE_SCHEMA: dict[str, object] = {
    "name": "update_work_item",
    "description": (
        "Change an item's fields. Status (open, on_hold, done), the doer, waits, a firm "
        "due, and lead time apply at once; owner, title, target, area, sharing, drop, "
        "and decision settings are held for the person this token acts for; notes are "
        "never changed by an agent. Pass expect with the values you read: a stale field "
        "is held. Dates use set_work_date."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "item": _ITEM,
            "changes": {
                "type": "object",
                "description": f"Field to new value. Fields: {', '.join(sorted(UPDATABLE))}.",
            },
            "expect": {
                "type": "object",
                "description": "Field to the value you read before writing.",
            },
            **_WRITE_PROPS,
        },
        "required": ["item", "changes", "why", "source"],
    },
}

CREATE_SCHEMA: dict[str, object] = {
    "name": "add_work_item",
    "description": (
        "Add an item. A task applies at once under its parent; a project, decision, or "
        "option lands Proposed until an owner says yes."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "type": {"type": "string", "enum": list(ITEM_TYPES)},
            "title": {"type": "string"},
            "parent": {**_ITEM, "description": "The parent's ref; none for a project."},
            "fields": {
                "type": "object",
                "description": "Other fields, as update_work_item.",
            },
            **_WRITE_PROPS,
        },
        "required": ["type", "title", "why", "source"],
    },
}

DATE_SCHEMA: dict[str, object] = {
    "name": "set_work_date",
    "description": (
        "Set, move, or clear one of an item's dates (start, finish, booked, started), "
        "with the source that states it. A move needs a why."
    ),
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "item": _ITEM,
            "kind": {"type": "string", "enum": list(DATE_KINDS)},
            "value": {"type": ["string", "null"], "description": "YYYY-MM-DD or null."},
            "expect": {"type": ["string", "null"], "description": "The date you read."},
            **_WRITE_PROPS,
        },
        "required": ["item", "kind", "value", "why", "source"],
    },
}

BLOCKER_SCHEMA: dict[str, object] = {
    "name": "add_work_blocker",
    "description": "Record that one item blocks another, as a source states.",
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "item": _ITEM,
            "blocker": {**_ITEM, "description": "The item that blocks it."},
            **_WRITE_PROPS,
        },
        "required": ["item", "blocker", "why", "source"],
    },
}

type Handler = Callable[
    [Mapping[str, object], ServicePrincipal, ToolContext], Awaitable[dict[str, object]]
]


@define(frozen=True, slots=True)
class AgentTool:
    schema: Mapping[str, object]
    scope: str
    handler: Handler
    writes: bool = False

    @property
    def name(self) -> str:
        return str(self.schema["name"])


def _ctx(args: Mapping[str, object], principal: ServicePrincipal) -> WriteContext:
    return WriteContext(
        actor=Actor(
            kind="agent",
            channel="mcp",
            for_person_id=principal.for_person_id,
            token_name=principal.name,
            role=principal.role,
            agent_label=check_agent_label(args.get("agent_label")),
        ),
        why=str(args.get("why") or ""),
        source=str(args.get("source") or ""),
    )


def _dry(args: Mapping[str, object]) -> bool:
    return args.get("dry_run", True) is not False


async def _item_id(key: object) -> UUID:
    return (await find_work_item(key)).id


def _typed(changes: Mapping[str, object]) -> dict[str, object]:
    return {
        k: parse_field(k, None if v is None else str(v))
        if isinstance(v, str) or v is None
        else v
        for k, v in changes.items()
    }


def _texts(values: object) -> dict[str, str | None]:
    if not isinstance(values, dict):
        return {}
    raw = cast(dict[str, object], values)
    return {k: None if v is None else str(v) for k, v in raw.items()}


async def _read_search(
    args: Mapping[str, object], _p: ServicePrincipal, ctx: ToolContext
) -> dict[str, object]:
    return await handle_search_work(dict(args), ctx)


async def _read_item(
    args: Mapping[str, object], _p: ServicePrincipal, ctx: ToolContext
) -> dict[str, object]:
    return await handle_get_work_item(dict(args), ctx)


async def _update(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    changes = args.get("changes")
    if not isinstance(changes, dict) or not changes:
        raise ToolExecutionError("changes names at least one field")
    command = AgentUpdateCommand(
        item_id=await _item_id(args["item"]),
        changes=_typed(cast(dict[str, object], changes)),
        expect=_texts(args.get("expect")),
        ctx=_ctx(args, principal),
        dry_run=_dry(args),
    )
    result = await execute_use_case(
        lambda uow: AgentUpdateItemUseCase().execute(command, uow)
    )
    if not command.dry_run:
        event_bus.broadcast("work")
    return {
        "ref": format_ref(result.item.ref),
        "dry_run": command.dry_run,
        "fields": [
            {
                "field": f.field,
                "outcome": f.outcome,
                "old": f.old,
                "new": f.new,
                "reason": f.reason,
            }
            for f in result.fields
        ],
    }


async def _create(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    item_type = str(args["type"])
    if item_type not in ITEM_TYPES:
        raise ToolExecutionError(f"type is one of {', '.join(ITEM_TYPES)}")
    parent = await _item_id(args["parent"]) if args.get("parent") else None
    fields = args.get("fields")
    command = AgentCreateCommand(
        type=item_type,
        title=str(args["title"]),
        parent_id=parent,
        fields=_typed(cast(dict[str, object], fields))
        if isinstance(fields, dict)
        else {},
        ctx=_ctx(args, principal),
        dry_run=_dry(args),
    )
    result = await execute_use_case(
        lambda uow: AgentCreateItemUseCase().execute(command, uow)
    )
    if result.item is None:
        return {"dry_run": True, "would_create": item_type, "status": result.status}
    event_bus.broadcast("work")
    return {
        "dry_run": False,
        "ref": format_ref(result.item.ref),
        "status": result.status,
    }


async def _date(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    kind = str(args["kind"])
    if kind not in DATE_KINDS:
        raise ToolExecutionError(f"kind is one of {', '.join(DATE_KINDS)}")
    command = AgentDateCommand(
        item_id=await _item_id(args["item"]),
        kind=kind,
        value=date.fromisoformat(str(args["value"])) if args.get("value") else None,
        expect=None if args.get("expect") is None else str(args["expect"]),
        ctx=_ctx(args, principal),
        dry_run=_dry(args),
    )
    result = await execute_use_case(
        lambda uow: AgentSetDateUseCase().execute(command, uow)
    )
    if not command.dry_run:
        event_bus.broadcast("work")
    return {
        "dry_run": command.dry_run,
        "kind": kind,
        "outcome": result.outcome,
        "old": result.old,
        "new": result.new,
    }


async def _blocker(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    item_id = await _item_id(args["item"])
    blocker_id = await _item_id(args["blocker"])
    if _dry(args):
        return {"dry_run": True, "would_link": True}
    command = AddLinkCommand(
        item_id=item_id, blocker_id=blocker_id, ctx=_ctx(args, principal)
    )
    await execute_use_case(lambda uow: AddLinkUseCase().execute(command, uow))
    event_bus.broadcast("work")
    return {"dry_run": False, "linked": True}


AGENT_TOOLS: Final[tuple[AgentTool, ...]] = (
    AgentTool(SEARCH_WORK_SCHEMA, READ, _read_search),
    AgentTool(GET_WORK_ITEM_SCHEMA, READ, _read_item),
    AgentTool(UPDATE_SCHEMA, WRITE, _update, writes=True),
    AgentTool(CREATE_SCHEMA, WRITE, _create, writes=True),
    AgentTool(DATE_SCHEMA, WRITE, _date, writes=True),
    AgentTool(BLOCKER_SCHEMA, WRITE, _blocker, writes=True),
)


def tools_for(scopes: tuple[str, ...]) -> list[AgentTool]:
    """The tools a token's scopes allow, as Atlassian's MCP server filters its list."""
    return [t for t in AGENT_TOOLS if t.scope in scopes]
