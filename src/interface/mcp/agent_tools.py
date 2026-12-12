"""The tracker tools agents call on the remote MCP endpoint.

Reads reuse chat's tracker reads. Every write takes ``why``, ``source``, ``expect`` (the
values the agent read), ``dry_run`` (default true), and an optional self-declared
``agent_label``, and applies, holds, or refuses each change by tier
(``src/application/use_cases/work/agent_writes.py``). Filing a capture takes no
``source``: the capture is the source. A token sees only the tools its scopes allow.
"""

from collections.abc import Awaitable, Callable, Mapping
from datetime import date
from typing import Final, cast
from uuid import UUID

from attrs import define

from src.application.chat.protocols import ToolContext
from src.application.chat.tools import tool_schema
from src.application.chat.tracker_tools import (
    GET_WORK_ITEM_SCHEMA,
    ITEM_PROP,
    SEARCH_WORK_SCHEMA,
    find_work_item,
    handle_get_work_item,
    handle_search_work,
)
from src.application.chat.user_data import UserData
from src.application.runner import UseCase, dry_run_use_case, execute_use_case
from src.application.use_cases._shared.tracker_writes import (
    UPDATABLE,
    Actor,
    WriteContext,
)
from src.application.use_cases.service_tokens import ServicePrincipal
from src.application.use_cases.work.agent_writes import (
    AgentCreateCommand,
    AgentDateCommand,
    agent_create_item,
    agent_set_date,
    agent_update_item,
)
from src.application.use_cases.work.first_view import open_captures
from src.application.use_cases.work.held import parse_field
from src.application.use_cases.work.links import add_link
from src.application.use_cases.work.notices import NewItem, file_capture
from src.domain.entities.work import (
    AGENT_LABEL_MAX,
    DATE_KINDS,
    ITEM_TYPES,
    ItemType,
    check_agent_label,
    format_ref,
)
from src.domain.exceptions import ToolExecutionError

READ: Final = "tracker:read"
WRITE: Final = "tracker:write"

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

UPDATE_SCHEMA = tool_schema(
    "update_work_item",
    (
        "Change an item's fields. Status (open, on_hold, done), the doer, waits, a firm "
        "due, and lead time apply at once; owner, title, target, area, sharing, drop, "
        "and decision settings are held for the person this token acts for; notes are "
        "never changed by an agent. Pass expect with the values you read: a stale field "
        "is held. Dates use set_work_date."
    ),
    {
        "item": ITEM_PROP,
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
    ["item", "changes", "why", "source"],
)

CREATE_SCHEMA = tool_schema(
    "add_work_item",
    (
        "Add an item. A task applies at once under its parent; a project, decision, or "
        "option lands Proposed until an owner says yes. Set proposed for a task the "
        "source does not state plainly: it lands Proposed too, as does any item with a "
        "field in fields that update_work_item holds."
    ),
    {
        "type": {"type": "string", "enum": list(ITEM_TYPES)},
        "title": {"type": "string"},
        "parent": {
            **ITEM_PROP,
            "description": "The parent's ref; none for a project.",
        },
        "fields": {
            "type": "object",
            "description": "Other fields, as update_work_item.",
        },
        "proposed": {
            "type": "boolean",
            "description": (
                "Default false: a task applies at once. True when the source does not "
                "state the task plainly: it lands Proposed, out of open counts until an "
                "owner says yes."
            ),
        },
        **_WRITE_PROPS,
    },
    ["type", "title", "why", "source"],
)

DATE_SCHEMA = tool_schema(
    "set_work_date",
    (
        "Set, move, or clear one of an item's dates (start, finish, booked, started), "
        "with the source that states it. A move needs a why."
    ),
    {
        "item": ITEM_PROP,
        "kind": {"type": "string", "enum": list(DATE_KINDS)},
        "value": {"type": ["string", "null"], "description": "YYYY-MM-DD or null."},
        "expect": {"type": ["string", "null"], "description": "The date you read."},
        **_WRITE_PROPS,
    },
    ["item", "kind", "value", "why", "source"],
)

LIST_CAPTURES_SCHEMA = tool_schema(
    "list_captures",
    (
        "The open captures of the person this token acts for: thoughts sent from their "
        "daily notice, each waiting to be filed with file_capture or dismissed by them."
    ),
    {},
)

FILE_CAPTURE_SCHEMA = tool_schema(
    "file_capture",
    (
        "File one open capture of the person this token acts for, in one write: onto "
        "an existing item (item), or as a new item (type, title, and parent but for a "
        "project), which lands Proposed until an owner says yes. The capture is the "
        "source: its words go on the item's history and it is marked filed with the "
        "item. A capture already filed or dismissed, or another person's, is refused."
    ),
    {
        "capture": {"type": "string", "description": "The capture's id."},
        "item": {**ITEM_PROP, "description": "An existing item to file it onto."},
        "type": {"type": "string", "enum": list(ITEM_TYPES)},
        "title": {"type": "string", "description": "A new item's title."},
        "parent": {
            **ITEM_PROP,
            "description": "A new item's parent; none for a project.",
        },
        **{k: v for k, v in _WRITE_PROPS.items() if k != "source"},
    },
    ["capture", "why"],
)

BLOCKER_SCHEMA = tool_schema(
    "add_work_blocker",
    "Record that one item blocks another, as a source states.",
    {
        "item": ITEM_PROP,
        "blocker": {**ITEM_PROP, "description": "The item that blocks it."},
        **_WRITE_PROPS,
    },
    ["item", "blocker", "why", "source"],
)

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


def _ctx(
    args: Mapping[str, object],
    principal: ServicePrincipal,
    source: str | None = None,
) -> WriteContext:
    return WriteContext(
        actor=Actor.agent(principal, check_agent_label(args.get("agent_label"))),
        why=str(args.get("why") or ""),
        source=source or str(args.get("source") or ""),
    )


def _dry(args: Mapping[str, object]) -> bool:
    return args.get("dry_run", True) is not False


async def _run[**P, R](
    args: Mapping[str, object], use_case: UseCase[P, R], /, *a: P.args, **k: P.kwargs
) -> R:
    """Run a write, or on a dry run the same write rolled back: every check, nothing kept."""
    runner = dry_run_use_case if _dry(args) else execute_use_case
    return await runner(use_case, *a, **k)


_WOULD: Final = {"applied": "would apply", "held": "would hold"}


def _said(outcome: str, dry_run: bool) -> str:
    """An outcome as a dry run reports it: what would apply or be held."""
    return _WOULD.get(outcome, outcome) if dry_run else outcome


async def _item_id(key: object) -> UUID:
    return (await find_work_item(key)).id


async def _parent_id(args: Mapping[str, object]) -> UUID | None:
    return await _item_id(args["parent"]) if args.get("parent") else None


def _item_type(args: Mapping[str, object]) -> ItemType:
    item_type = str(args.get("type"))
    if item_type not in ITEM_TYPES:
        raise ToolExecutionError(f"type is one of {', '.join(ITEM_TYPES)}")
    return item_type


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
    dry_run = _dry(args)
    result = await _run(
        args,
        agent_update_item,
        _ctx(args, principal),
        await _item_id(args["item"]),
        _typed(cast(dict[str, object], changes)),
        _texts(args.get("expect")),
    )
    return {
        "ref": format_ref(result.item.ref),
        "dry_run": dry_run,
        "fields": [
            {
                "field": f.field,
                "outcome": _said(f.outcome, dry_run),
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
    item_type = _item_type(args)
    fields = args.get("fields")
    command = AgentCreateCommand(
        type=item_type,
        title=str(args["title"]),
        parent_id=await _parent_id(args),
        fields=_typed(cast(dict[str, object], fields))
        if isinstance(fields, dict)
        else {},
        ctx=_ctx(args, principal),
        proposed=args.get("proposed") is True,
    )
    item = await _run(args, agent_create_item, command)
    if _dry(args):
        return {"dry_run": True, "would_create": item_type, "status": item.status}
    return {"dry_run": False, "ref": format_ref(item.ref), "status": item.status}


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
    )
    result = await _run(args, agent_set_date, command)
    return {
        "dry_run": _dry(args),
        "kind": kind,
        "outcome": _said(result.outcome, _dry(args)),
        "old": result.old,
        "new": result.new,
    }


async def _blocker(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    ctx = _ctx(args, principal)
    item_id = await _item_id(args["item"])
    await _run(args, add_link, ctx, item_id, await _item_id(args["blocker"]))
    return (
        {"dry_run": True, "would_link": True}
        if _dry(args)
        else {"dry_run": False, "linked": True}
    )


async def _list_captures(
    _args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    if principal.for_person_id is None:
        raise ToolExecutionError("This token acts for no person")
    captures = await execute_use_case(open_captures, principal.for_person_id)
    return {
        "captures": [
            {
                "id": str(c.id),
                "text": UserData(c.text),
                "captured_at": c.captured_at.isoformat(),
            }
            for c in captures
        ]
    }


async def _file_capture(
    args: Mapping[str, object], principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    onto_item = bool(args.get("item"))
    if onto_item == bool(args.get("type") or args.get("title")):
        raise ToolExecutionError(
            "Give item to file onto, or type and title for a new item, not both"
        )
    try:
        capture_id = UUID(str(args["capture"]))
    except ValueError as e:
        raise ToolExecutionError("capture is a capture's id") from e
    onto = (
        await _item_id(args["item"])
        if onto_item
        else NewItem(_item_type(args), str(args["title"]), await _parent_id(args))
    )
    ctx = _ctx(args, principal, source=f"capture {capture_id}")
    dry_run = _dry(args)
    target = await _run(args, file_capture, ctx, capture_id, onto)
    return {
        "dry_run": dry_run,
        "capture": str(capture_id),
        "ref": None if dry_run and not onto_item else format_ref(target.ref),
        "new": not onto_item,
        "status": target.status,
    }


AGENT_TOOLS: Final[tuple[AgentTool, ...]] = (
    AgentTool(SEARCH_WORK_SCHEMA, READ, _read_search),
    AgentTool(GET_WORK_ITEM_SCHEMA, READ, _read_item),
    AgentTool(LIST_CAPTURES_SCHEMA, READ, _list_captures),
    AgentTool(UPDATE_SCHEMA, WRITE, _update, writes=True),
    AgentTool(CREATE_SCHEMA, WRITE, _create, writes=True),
    AgentTool(DATE_SCHEMA, WRITE, _date, writes=True),
    AgentTool(BLOCKER_SCHEMA, WRITE, _blocker, writes=True),
    AgentTool(FILE_CAPTURE_SCHEMA, WRITE, _file_capture, writes=True),
)


def tools_for(scopes: tuple[str, ...]) -> list[AgentTool]:
    """The tools a token's scopes allow, as Atlassian's MCP server filters its list."""
    return [t for t in AGENT_TOOLS if t.scope in scopes]
