"""The home tools agents call on the remote MCP endpoint.

Each tool's arguments are a model: its listing's input schema comes from the model, and
every call is checked against it before anything runs, so a missing, unknown, or
mistyped argument is refused with the field's path, as the ext routes refuse a body.
Reads reuse chat's home reads. Every write takes ``why``, ``source``, ``expect`` (the
values the agent read), ``dry_run`` (default true), and an optional self-declared
``agent_label``. Each applies at once, on any item, or is refused when it breaks a
rule; nothing waits for a person. A dry run is the write rolled back. Filing a capture
takes no ``source``: the capture is the source. A token sees only the tools its scopes
allow.
"""

from collections.abc import Awaitable, Callable, Iterable, Mapping, Set
from datetime import date
from pathlib import Path
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from attrs import define
from mcp_types import ToolAnnotations
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from src.application.chat.home_tools import (
    handle_get_item,
    handle_search_items,
    lookup_item,
)
from src.application.chat.protocols import ToolContext
from src.application.chat.user_data import UserData
from src.application.runner import UseCase, dry_run_use_case, execute_use_case
from src.application.use_cases._shared.app_links import (
    REVIEW_PATH,
    app_url,
    party_path,
    place_path,
)
from src.application.use_cases._shared.home_writes import Actor, WriteContext
from src.application.use_cases.home.agent_writes import (
    ORDER_FIELDS,
    AgentChooseCommand,
    AgentCreateCommand,
    AgentDateCommand,
    AgentMergeCommand,
    AgentMergePartyCommand,
    AgentMergeResult,
    AgentMoveCommand,
    AgentMoveResult,
    AgentOrderCommand,
    AgentRecordCommand,
    AgentRecordResult,
    AgentUpdateResult,
    BatchResult,
    BatchStep,
    FieldChange,
    RestoredRecord,
    agent_apply_batch,
    agent_choose,
    agent_create_item,
    agent_delete_item,
    agent_merge_party,
    agent_move_item,
    agent_place_item,
    agent_reopen,
    agent_set_date,
    agent_set_party,
    agent_set_phase,
    agent_set_place,
    agent_undo_batch,
    agent_update_item,
)
from src.application.use_cases.home.blockers import add_blocker, end_item_blocker
from src.application.use_cases.home.first_view import open_captures
from src.application.use_cases.home.notices import NewItem, file_capture
from src.application.use_cases.home.reads import item_link, list_phases
from src.application.use_cases.service_tokens import ServicePrincipal
from src.domain.entities.home import (
    AGENT_LABEL_MAX,
    POSITION_MAX,
    DateKind,
    ItemType,
    Party,
    PartyKind,
    Phase,
    Place,
    Priority,
    check_agent_label,
    format_ref,
)
from src.domain.exceptions import ToolExecutionError
from src.interface.api.schemas.home import ItemFields

READ: Final = "home:read"
WRITE: Final = "home:write"

# A party's or place's name: one line, trimmed, not blank. Other names are stored one
# per line, so a line break would split one name into two.
type Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=200),
    Field(pattern=r"^[^\r\n]*$"),
]

# A party's trade or license, or a place's area key: one line, trimmed; blank clears it,
# as the Home page's forms do.
type Line = Annotated[
    str,
    StringConstraints(strip_whitespace=True, max_length=200),
    Field(pattern=r"^[^\r\n]*$"),
]

type RecordKey = Annotated[
    Name, Field(description="Its id, its name, or one of its other names.")
]

type Ref = Annotated[
    str,
    Field(
        min_length=1,
        description="The item's ref (W-12) or a former ID from the old tracker.",
    ),
]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Said(_Args):
    why: str = Field(min_length=1, description="Why the change is made.")
    dry_run: bool = Field(
        default=True,
        description="Default true: report what would apply or be refused, and keep nothing.",
    )
    agent_label: str | None = Field(
        default=None,
        max_length=AGENT_LABEL_MAX,
        description=(
            "Optional: a short name for the agent making the change, kept on it and "
            "shown beside the token's name, so agents that share a token are told "
            "apart. Self-declared: it is not checked and proves nothing about who "
            f"wrote. 1-{AGENT_LABEL_MAX} letters, digits, spaces, dots, dashes, or "
            "underscores."
        ),
    )


class _Write(_Said):
    source: str = Field(
        min_length=1,
        description=(
            "What shows it: a message, booking, invoice, or ledger row (its id). "
            "Marking work done needs a source that shows the work done."
        ),
    )


class AgentFields(ItemFields):
    """An item's fields as an agent sends them; a field not named here is refused."""

    replaces_id: UUID | None = None


class SearchArgs(_Args):
    query: str | None = Field(default=None, description="Words in the title or notes.")
    type: ItemType | None = None
    state: str | None = Field(default=None, description="A computed state, e.g. late.")
    open_only: bool = Field(default=True, description="Default true.")


class ItemArgs(_Args):
    item: Ref


class NoArgs(_Args):
    pass


class UpdateArgs(_Write):
    item: Ref
    changes: AgentFields = Field(description="Field to new value.")
    expect: dict[str, str | None] = Field(
        default_factory=dict, description="Field to the value you read before writing."
    )

    @model_validator(mode="after")
    def _names_a_field(self) -> Self:
        if not self.changes.model_fields_set:
            raise ValueError("changes names at least one field")
        return self


class CreateArgs(_Write):
    type: ItemType
    title: str = Field(min_length=1, max_length=300)
    parent: Ref | None = Field(
        default=None, description="The parent's ref; none for a project."
    )
    fields: AgentFields = Field(
        default_factory=AgentFields, description="Other fields, as update_item."
    )


class DateArgs(_Write):
    item: Ref
    kind: DateKind
    value: date | None = Field(description="YYYY-MM-DD or null.")
    expect: date | None = Field(default=None, description="The date you read.")


class ChooseArgs(_Write):
    decision: Ref
    options: list[Ref] = Field(
        default_factory=list,
        description=(
            "The chosen options' refs: one for a pick-one decision, one or more for "
            "pick-any; none for a decision with no options, which needs outcome."
        ),
    )
    outcome: str | None = Field(
        default=None, description="What was decided, in words; optional with options."
    )

    def command(self) -> AgentChooseCommand:
        return AgentChooseCommand(self.decision, self.options, self.outcome)


class ReopenArgs(_Write):
    decision: Ref
    why: str = Field(
        min_length=1,
        description=(
            "Who asked and their own words, in quotation marks: "
            'Alice asked: "let\'s look at the decks again". Refused without a quote that says more than a title.'
        ),
    )


class BlockerArgs(_Write):
    item: Ref
    blocker: Ref = Field(description="The item that blocks it.")


class _RecordArgs(_Write):
    name: Name | None = None
    other_names: list[Name] | None = Field(
        default=None, description="Its other names, all of them: the list is replaced."
    )

    def changes(self) -> dict[str, object]:
        """The record's fields the call names; a blank line clears its field."""
        sent = self.model_dump(include=set(_RECORD_FIELDS), exclude_unset=True)
        if "other_names" in sent:
            sent["other_names"] = tuple(sent["other_names"] or ())
        for f in _LINES:
            if f in sent:
                sent[f] = sent[f] or None
        return sent


class PartyArgs(_RecordArgs):
    party: RecordKey | None = Field(
        default=None,
        description="The party to change; leave it out to add one (name and kind).",
    )
    kind: PartyKind | None = None
    member_of: RecordKey | None = Field(
        default=None, description="The group it is a member of; null for none."
    )
    trade: Line | None = Field(default=None, description="Its trade; null for none.")
    license: Line | None = Field(
        default=None, description="Its license number; null for none."
    )
    reach_by: RecordKey | None = Field(
        default=None, description="The party to reach it through; null for none."
    )
    referred_by: RecordKey | None = Field(
        default=None, description="The party that referred it; null for none."
    )
    person_id: UUID | None = Field(
        default=None,
        description=(
            "The household person this party is, so a task it does reaches their "
            "list; null for none."
        ),
    )

    @model_validator(mode="after")
    def _adds_or_changes(self) -> Self:
        _check_record_args(self, self.party, ("name", "kind"))
        return self


class MergePartyArgs(_Write):
    party: RecordKey = Field(description="The duplicate, which is retired.")
    into: RecordKey = Field(description="The party it merges into, which stays.")

    def command(self) -> AgentMergePartyCommand:
        return AgentMergePartyCommand(self.party, self.into)


class PlaceArgs(_RecordArgs):
    place: RecordKey | None = Field(
        default=None, description="The place to change; leave it out to add one (name)."
    )
    part_of: RecordKey | None = Field(
        default=None, description="The place it is part of; null for none."
    )
    area_key: Line | None = Field(
        default=None,
        description="The key of the plan area its work counts toward; null for none.",
    )

    @model_validator(mode="after")
    def _adds_or_changes(self) -> Self:
        _check_record_args(self, self.place, ("name",))
        return self


_LINES: Final = frozenset({"trade", "license", "area_key"})
_RECORD_FIELDS: Final = frozenset({
    "name",
    "other_names",
    "kind",
    "member_of",
    "reach_by",
    "referred_by",
    "person_id",
    "part_of",
    *_LINES,
})


def _check_record_args(
    args: _RecordArgs, record: str | None, needed: tuple[str, ...]
) -> None:
    sent = args.model_fields_set & _RECORD_FIELDS
    if record is None:
        missing = [f for f in needed if getattr(args, f) is None]
        if missing:
            raise ValueError(f"A new record needs {' and '.join(missing)}")
    elif not sent:
        raise ValueError("Name at least one field to change")
    for f in ("name", "kind", "other_names"):
        if f in sent and getattr(args, f, ...) is None:
            raise ValueError(f"{f} cannot be null")


class ItemPlaceArgs(_Write):
    item: Ref
    place: RecordKey


_PHASE_FIELDS: Final = frozenset({"name", "position", "starts_on", "ends_on"})


class _PhaseFields(_Args):
    phase: RecordKey | None = Field(
        default=None,
        description=(
            "The phase to change, by id or name; leave it out to add one (name and "
            "position)."
        ),
    )
    name: Name | None = None
    position: int | None = Field(
        default=None,
        ge=0,
        le=POSITION_MAX,
        description="Its place in the order of phases, from 0.",
    )
    starts_on: date | None = Field(
        default=None, description="The day it starts, YYYY-MM-DD; null for none."
    )
    ends_on: date | None = Field(
        default=None, description="The day it ends, YYYY-MM-DD; null for none."
    )

    @model_validator(mode="after")
    def _adds_or_changes(self) -> Self:
        sent = self.model_fields_set & _PHASE_FIELDS
        if self.phase is None and (self.name is None or self.position is None):
            raise ValueError("A new phase needs name and position")
        if self.phase is not None and not sent:
            raise ValueError("Name at least one field to change")
        for f in ("name", "position"):
            if f in sent and getattr(self, f) is None:
                raise ValueError(f"{f} cannot be null")
        return self

    def command(self, ctx: WriteContext) -> AgentRecordCommand:
        sent = self.model_dump(include=set(_PHASE_FIELDS), exclude_unset=True)
        return AgentRecordCommand(ctx, self.phase, sent)


class _MoveFields(_Args):
    item: Ref
    type: ItemType = Field(description="Its type after the move.")
    parent: Ref | None = Field(
        default=None, description="The new parent's ref; none to make it a project."
    )

    def command(self) -> AgentMoveCommand:
        return AgentMoveCommand(self.item, self.type, self.parent)


class _OrderFields(_Args):
    item: Ref
    phase: RecordKey | None = Field(
        default=None,
        description="A project's phase, by id or name; null takes it out of its phase.",
    )
    priority: Priority | None = Field(
        default=None, description="A project's priority within its phase; null clears."
    )
    position: int | None = Field(
        default=None,
        ge=0,
        le=POSITION_MAX,
        description="The item's place in its group, from 0; null is last.",
    )

    @model_validator(mode="after")
    def _names_a_field(self) -> Self:
        if not self.model_fields_set & ORDER_FIELDS:
            raise ValueError("Name phase, priority, or position")
        return self

    def command(self) -> AgentOrderCommand:
        changes = self.model_dump(include=set(ORDER_FIELDS), exclude_unset=True)
        return AgentOrderCommand(self.item, changes)


class PhaseArgs(_Write, _PhaseFields):
    pass


class MoveArgs(_Write, _MoveFields):
    pass


class PhaseStep(_PhaseFields):
    kind: Literal["set_phase"]


class MoveStep(_MoveFields):
    kind: Literal["move_item"]


class MergeStep(_Args):
    kind: Literal["merge_item"]
    item: Ref = Field(description="The item that closes Merged.")
    into: Ref = Field(description="The item it merges into, which stays.")

    def command(self) -> AgentMergeCommand:
        return AgentMergeCommand(self.item, self.into)


class OrderStep(_OrderFields):
    kind: Literal["update_item"]


class BatchArgs(_Write):
    changes: list[
        Annotated[
            PhaseStep | MoveStep | OrderStep | MergeStep, Field(discriminator="kind")
        ]
    ] = Field(
        min_length=1,
        max_length=500,
        description=(
            "The changes, in order. kind is set_phase (as that tool), "
            "move_item (as that tool), merge_item (item and into), or "
            "update_item with item and only phase (by id or name), priority, or "
            "position."
        ),
    )


class DeleteArgs(_Write):
    item: Ref


class UndoBatchArgs(_Write):
    batch: UUID = Field(description="The id apply_batch answered as batch.")


class FileCaptureArgs(_Said):
    capture: UUID = Field(description="The capture's id.")
    item: Ref | None = Field(
        default=None, description="An existing item to file it onto."
    )
    type: ItemType | None = None
    title: str | None = Field(default=None, description="A new item's title.")
    parent: Ref | None = Field(
        default=None, description="A new item's parent; none for a project."
    )

    @model_validator(mode="after")
    def _one_place(self) -> Self:
        if (self.item is None) == (self.type is None or self.title is None):
            raise ValueError(
                "Give item to file onto, or type and title for a new item, not both"
            )
        return self


# Conventions for an agent with no other rules, each in the descriptions it applies to.
_TITLES: Final = "To a person, name an item by its title; a ref is for tool calls only."
_SAY_FIRST: Final = (
    "Before a call with dry_run false, say in plain words what will change. "
    "Leave agent_label empty unless your own rules give you one."
)
_SOURCE: Final = (
    'source says who said it, where, and when ("Alice, in chat, 12 December 2026"), '
    "or names the message, booking, invoice, or ledger row."
)
_REFUSED: Final = (
    "A refusal is final: tell the person its reason, and do not try another way."
)
_LINK: Final = (
    "Each item's url is its page in couplefins: give the person the link when they ask "
    "for an item or where to see it."
)
_UNDO_LINK: Final = (
    "The reply gives url, the page of what changed (none for a phase, a batch, or "
    "its undo), and "
    "undo_url, the review page that lists the change, with an Undo unless it added a "
    "party, place, or phase: give the person the link they need."
)
_WRITE: Final = f"{_SAY_FIRST} {_SOURCE} {_REFUSED} {_UNDO_LINK}"
_NO_FIGURES: Final = "Put no amount in a title or field: Home keeps no figures."
_DUE_AND_TARGET: Final = (
    "A firm due is a date an outside party set, with who set it; a target is the "
    "owners' own date, and a missed target is never late."
)


type Run = Callable[
    [Mapping[str, object], ServicePrincipal, ToolContext], Awaitable[dict[str, object]]
]


# What a tool does to the records: reads them, only adds (a record, a blocker, an item
# at a place, a filed capture), or changes or ends what is there.
type Effect = Literal["reads", "adds", "changes"]


@define(frozen=True, slots=True)
class AgentTool:
    name: str
    description: str
    scope: str
    args: type[BaseModel]
    # Checks the arguments against ``args``, then calls the tool.
    run: Run
    effect: Effect = "reads"

    @property
    def writes(self) -> bool:
        return self.effect != "reads"

    @property
    def schema(self) -> dict[str, object]:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.args.model_json_schema(),
        }

    @property
    def annotations(self) -> ToolAnnotations:
        """The hints a client groups and asks about tools by; the scope check and the
        rules guard the records, not these."""
        return ToolAnnotations(
            read_only_hint=not self.writes,
            destructive_hint=self.effect == "changes",
            idempotent_hint=not self.writes,
            open_world_hint=False,
        )


def _tool[A: BaseModel](
    name: str,
    description: str,
    scope: str,
    args: type[A],
    handler: Callable[[A, ServicePrincipal, ToolContext], Awaitable[dict[str, object]]],
    effect: Effect = "reads",
) -> AgentTool:
    async def run(
        raw: Mapping[str, object], principal: ServicePrincipal, ctx: ToolContext
    ) -> dict[str, object]:
        return await handler(args.model_validate(raw), principal, ctx)

    return AgentTool(name, description, scope, args, run, effect)


def _ctx(
    args: _Said, principal: ServicePrincipal, source: str | None = None
) -> WriteContext:
    return WriteContext(
        actor=Actor.agent(principal, check_agent_label(args.agent_label)),
        why=args.why,
        source=source or (args.source if isinstance(args, _Write) else None),
    )


async def _run[**P, R](
    args: _Said, use_case: UseCase[P, R], /, *a: P.args, **k: P.kwargs
) -> R:
    """Run a write, or on a dry run the same write rolled back: every check, nothing kept."""
    runner = dry_run_use_case if args.dry_run else execute_use_case
    return await runner(use_case, *a, **k)


async def _links(
    dry_run: bool, item_id: UUID | None = None, path: str | None = None
) -> dict[str, object]:
    """A write's links: ``url``, the page of the item (or ``path``) it changed, and
    ``undo_url``, the review page where its Undo is. None on a dry run."""
    if dry_run:
        return {}
    page = await execute_use_case(item_link, item_id) if item_id else path
    return {
        **({"url": app_url(page)} if page else {}),
        "undo_url": app_url(REVIEW_PATH),
    }


def _outcome(dry_run: bool) -> str:
    """A write's outcome: applied, or on a dry run what would apply."""
    return "would apply" if dry_run else "applied"


async def _item_id(key: str) -> UUID:
    return (await lookup_item(key)).id


async def _parent_id(parent: str | None) -> UUID | None:
    return await _item_id(parent) if parent else None


async def _read_search(
    args: SearchArgs, _p: ServicePrincipal, ctx: ToolContext
) -> dict[str, object]:
    return await handle_search_items(args.model_dump(exclude_none=True), ctx)


async def _read_item(
    args: ItemArgs, _p: ServicePrincipal, ctx: ToolContext
) -> dict[str, object]:
    return await handle_get_item(args.model_dump(), ctx)


async def _update(
    args: UpdateArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(
        args,
        agent_update_item,
        _ctx(args, principal),
        await _item_id(args.item),
        args.changes.model_dump(exclude_unset=True),
        args.expect,
    )
    return {
        "ref": format_ref(result.item.ref),
        "dry_run": args.dry_run,
        "fields": [
            {
                "field": f.field,
                "outcome": _outcome(args.dry_run),
                "old": f.old,
                "new": f.new,
            }
            for f in result.fields
        ],
        **await _links(args.dry_run, result.item.id),
    }


async def _create(
    args: CreateArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    command = AgentCreateCommand(
        type=args.type,
        title=args.title,
        parent_id=await _parent_id(args.parent),
        fields=args.fields.model_dump(exclude_unset=True),
        ctx=_ctx(args, principal),
    )
    item = await _run(args, agent_create_item, command)
    if args.dry_run:
        return {"dry_run": True, "would_create": args.type, "status": item.status}
    return {
        "dry_run": False,
        "ref": format_ref(item.ref),
        "status": item.status,
        **await _links(False, item.id),
    }


async def _date(
    args: DateArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    command = AgentDateCommand(
        item_id=await _item_id(args.item),
        kind=args.kind,
        value=args.value,
        expect=args.expect.isoformat() if args.expect else None,
        ctx=_ctx(args, principal),
    )
    result = await _run(args, agent_set_date, command)
    return {
        "dry_run": args.dry_run,
        "kind": args.kind,
        "outcome": _outcome(args.dry_run),
        "old": result.old,
        "new": result.new,
        **await _links(args.dry_run, command.item_id),
    }


async def _choose(
    args: ChooseArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    decision = await _run(args, agent_choose, _ctx(args, principal), args.command())
    return {
        "dry_run": args.dry_run,
        "outcome": _outcome(args.dry_run),
        "ref": format_ref(decision.ref),
        "status": decision.status,
        **await _links(args.dry_run, decision.id),
    }


async def _reopen(
    args: ReopenArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(args, agent_reopen, _ctx(args, principal), args.decision)
    return {
        "dry_run": args.dry_run,
        "outcome": _outcome(args.dry_run),
        "ref": format_ref(result.decision.ref),
        "status": result.decision.status,
        "was": result.was,
        "reopened": [
            {
                "ref": format_ref(i.ref),
                "title": UserData(i.title),
                "type": i.type,
                "was": i.status,
            }
            for i in result.reopened
        ],
        **await _links(args.dry_run, result.decision.id),
    }


async def _blocker(
    args: BlockerArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    ctx = _ctx(args, principal)
    item_id = await _item_id(args.item)
    await _run(args, add_blocker, ctx, item_id, await _item_id(args.blocker))
    if args.dry_run:
        return {"dry_run": True, "would_link": True}
    return {"dry_run": False, "linked": True, **await _links(False, item_id)}


async def _end_blocker(
    args: BlockerArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    item = await lookup_item(args.item)
    blocker = await lookup_item(args.blocker)
    ended = await _run(
        args, end_item_blocker, _ctx(args, principal), item.id, blocker.id
    )
    return {
        "dry_run": args.dry_run,
        "ref": format_ref(item.ref),
        "blocker": format_ref(blocker.ref),
        "would_end" if args.dry_run else "ended": ended,
        **await _links(args.dry_run or not ended, item.id),
    }


def _record(
    result: AgentRecordResult[Party] | AgentRecordResult[Place], dry_run: bool
) -> dict[str, object]:
    record = result.record
    own: dict[str, object] = (
        {
            "kind": record.kind,
            "trade": record.trade,
            "license": record.license,
            "person_id": str(record.person_id) if record.person_id else None,
        }
        if isinstance(record, Party)
        else {"area_key": record.area_key}
    )
    return {
        "id": None if dry_run and result.added else str(record.id),
        "name": record.name,
        "other_names": list(record.other_names),
        **own,
        **{
            name: {"id": str(r.id), "name": r.name} if r else None
            for name, r in result.linked.items()
        },
    }


async def _set_party(
    args: PartyArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    command = AgentRecordCommand(_ctx(args, principal), args.party, args.changes())
    result = await _run(args, agent_set_party, command)
    return {
        "dry_run": args.dry_run,
        "added": result.added,
        "party": _record(result, args.dry_run),
        **await _links(args.dry_run, path=party_path(result.record.id)),
    }


async def _merge_party(
    args: MergePartyArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(args, agent_merge_party, _ctx(args, principal), args.command())
    merge = result.merge
    return {
        "dry_run": args.dry_run,
        "outcome": _outcome(args.dry_run),
        "party": _record(result.kept, args.dry_run),
        "merged": {"id": str(merge.merged.id), "name": merge.merged.name},
        "moved": {
            "items": [
                {
                    "ref": format_ref(item.ref),
                    "title": UserData(item.title),
                    "fields": list(fields),
                }
                for item, fields in merge.items
            ],
            "parties": [
                {
                    "id": str(party.id),
                    "name": party.name,
                    "fields": [f.removesuffix("_id") for f in fields],
                }
                for party, fields in merge.parties
            ],
        },
        "not_carried": [
            {"field": d.field, "kept": d.kept, "dropped": d.dropped}
            for d in result.differed
        ],
        **await _links(args.dry_run, path=party_path(merge.kept.id)),
    }


async def _set_place(
    args: PlaceArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    command = AgentRecordCommand(_ctx(args, principal), args.place, args.changes())
    result = await _run(args, agent_set_place, command)
    return {
        "dry_run": args.dry_run,
        "added": result.added,
        "place": _record(result, args.dry_run),
        **await _links(args.dry_run, path=place_path(result.record.id)),
    }


def _item_place(
    *, end: bool
) -> Callable[
    [ItemPlaceArgs, ServicePrincipal, ToolContext], Awaitable[dict[str, object]]
]:
    async def handle(
        args: ItemPlaceArgs, principal: ServicePrincipal, _c: ToolContext
    ) -> dict[str, object]:
        item = await lookup_item(args.item)
        place = await _run(
            args, agent_place_item, _ctx(args, principal), item.id, args.place, end=end
        )
        said = (
            ("would_end" if args.dry_run else "ended")
            if end
            else ("would_place" if args.dry_run else "placed")
        )
        return {
            "dry_run": args.dry_run,
            "ref": format_ref(item.ref),
            "place": {"id": str(place.id), "name": place.name},
            said: True,
            **await _links(args.dry_run, item.id),
        }

    return handle


async def _list_captures(
    _args: NoArgs, principal: ServicePrincipal, _c: ToolContext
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
    args: FileCaptureArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    onto = (
        await _item_id(args.item)
        if args.item
        else NewItem(
            args.type or "task", args.title or "", await _parent_id(args.parent)
        )
    )
    ctx = _ctx(args, principal, source=f"capture {args.capture}")
    target = await _run(args, file_capture, ctx, args.capture, onto)
    return {
        "dry_run": args.dry_run,
        "capture": str(args.capture),
        "ref": None if args.dry_run and not args.item else format_ref(target.ref),
        "new": not args.item,
        "status": target.status,
        **await _links(args.dry_run, target.id),
    }


def _phase(phase: Phase, *, unsaved: bool = False) -> dict[str, object]:
    """A phase as replies give it; ``unsaved`` (a dry run's new phase) has no id."""
    return {
        "id": None if unsaved else str(phase.id),
        "name": UserData(phase.name),
        "position": phase.position,
        "starts_on": phase.starts_on.isoformat() if phase.starts_on else None,
        "ends_on": phase.ends_on.isoformat() if phase.ends_on else None,
    }


def _phase_result(result: AgentRecordResult[Phase], dry_run: bool) -> dict[str, object]:
    return _phase(result.record, unsaved=dry_run and result.added)


# The one definition, shipped in the image; no second copy to go stale.
_JOINT_PAYBACKS: Final = Path(__file__).resolve().parents[3] / "docs" / "advances.md"


async def _explain_joint_paybacks(  # ruff: ignore[unused-async] (the handler protocol is async)
    _args: NoArgs, _p: ServicePrincipal, _ctx: ToolContext
) -> dict[str, object]:
    return {"definition": _JOINT_PAYBACKS.read_text("utf-8")}


async def _list_phases(
    _args: NoArgs, _p: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    return {"phases": [_phase(p) for p in await execute_use_case(list_phases)]}


async def _set_phase(
    args: PhaseArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(args, agent_set_phase, args.command(_ctx(args, principal)))
    return {
        "dry_run": args.dry_run,
        "added": result.added,
        "phase": _phase_result(result, args.dry_run),
        **await _links(args.dry_run),
    }


def _moved(result: AgentMoveResult, dry_run: bool) -> dict[str, object]:
    return {
        "outcome": _outcome(dry_run),
        "ref": format_ref(result.item.ref),
        "type": result.item.type,
        "status": result.item.status,
        "parent": result.parent,
        "was": {"type": result.was_type, "parent": result.was_parent},
        "cleared": dict(result.cleared),
    }


async def _move(
    args: MoveArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    moved = await _run(args, agent_move_item, _ctx(args, principal), args.command())
    return {
        "dry_run": args.dry_run,
        **_moved(moved, args.dry_run),
        **await _links(args.dry_run, moved.item.id),
    }


def _fields(
    fields: Iterable[FieldChange], unsaved: Set[str] = frozenset()
) -> list[dict[str, object]]:
    """Each field a write set, its value None where it names a record ``unsaved``."""
    return [
        {"field": f.field, "old": f.old, "new": None if f.new in unsaved else f.new}
        for f in fields
    ]


def _step(result: BatchResult, dry_run: bool, unsaved: set[str]) -> dict[str, object]:
    outcome = _outcome(dry_run)
    match result:
        case AgentRecordResult():
            return {
                "kind": "set_phase",
                "outcome": outcome,
                "added": result.added,
                "phase": _phase_result(result, dry_run),
            }
        case AgentUpdateResult():
            return {
                "kind": "update_item",
                "outcome": outcome,
                "ref": format_ref(result.item.ref),
                "fields": _fields(result.fields, unsaved),
            }
        case AgentMoveResult():
            return {"kind": "move_item", **_moved(result, dry_run)}
        case AgentMergeResult():
            return {
                "kind": "merge_item",
                "outcome": outcome,
                "ref": format_ref(result.item.ref),
                "into": result.into,
            }


async def _batch(
    args: BatchArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    ctx = _ctx(args, principal)
    steps: list[BatchStep] = [
        c.command(ctx) if isinstance(c, PhaseStep) else c.command()
        for c in args.changes
    ]
    result = await _run(args, agent_apply_batch, ctx, steps)
    # A dry run's new phases are rolled back: their ids name nothing.
    unsaved = {
        str(r.record.id)
        for r in result.steps
        if args.dry_run and isinstance(r, AgentRecordResult) and r.added
    }
    return {
        "dry_run": args.dry_run,
        "count": len(result.steps),
        "changes": [_step(r, args.dry_run, unsaved) for r in result.steps],
        "batch": None if args.dry_run or result.batch is None else str(result.batch),
        **await _links(args.dry_run),
    }


async def _delete(
    args: DeleteArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(args, agent_delete_item, _ctx(args, principal), args.item)
    return {
        "dry_run": args.dry_run,
        "outcome": _outcome(args.dry_run),
        "ref": format_ref(result.item.ref),
        "title": UserData(result.item.title),
        "under": [
            {"ref": format_ref(i.ref), "title": UserData(i.title)} for i in result.under
        ],
    }


def _named(phase: Phase) -> dict[str, object]:
    return {"id": str(phase.id), "name": UserData(phase.name)}


def _restored(restored: RestoredRecord) -> dict[str, object]:
    r = restored.record
    named = {"phase": _named(r)} if isinstance(r, Phase) else {"ref": format_ref(r.ref)}
    return {**named, "fields": _fields(restored.fields)}


async def _undo_batch(
    args: UndoBatchArgs, principal: ServicePrincipal, _c: ToolContext
) -> dict[str, object]:
    result = await _run(args, agent_undo_batch, _ctx(args, principal), args.batch)
    return {
        "dry_run": args.dry_run,
        "outcome": _outcome(args.dry_run),
        "batch": str(args.batch),
        "restored": [_restored(r) for r in result.restored],
        "left": [_named(p) for p in result.left],
        **await _links(args.dry_run),
    }


AGENT_TOOLS: Final[tuple[AgentTool, ...]] = (
    _tool(
        "search_items",
        "List Home items (projects, tasks, decisions, options) with their computed "
        "state. Filter by text, type, state, or open only. Each item names its ref "
        f"(W-12), which the other item tools take. {_TITLES} {_LINK}",
        READ,
        SearchArgs,
        _read_search,
    ),
    _tool(
        "get_item",
        "One Home item in full: fields, computed state and flags, dates with their "
        "sources, blockers, places, items under it, and its change history. "
        f"{_TITLES} {_LINK}",
        READ,
        ItemArgs,
        _read_item,
    ),
    _tool(
        "list_captures",
        "The open captures of the person this token acts for: thoughts sent from their "
        "daily notice, each waiting to be filed with file_capture or dismissed by them.",
        READ,
        NoArgs,
        _list_captures,
    ),
    _tool(
        "update_item",
        "Change an item's fields: status, title, owner, doer, waits, dates of the "
        "item's own (asked_on, expect_by, target, firm_due), lead time, area, sharing, "
        "notes, a decision's settings, a project's phase_id (list_phases) and "
        "priority, and any item's position in its group, from 0: a project's group is "
        "its phase and priority, any other item's is its parent. A position is an "
        "insert, and the rest of the group is renumbered; null, or one past the end, "
        "is last. Every change applies at "
        "once, on any item, whoever owns it; its owner can undo it on the Home page. "
        "A status move that is never allowed (a decision to done, out of merged, to "
        "or from decided or final) refuses the call, and nothing is kept. Pass expect "
        "with the values you read: the change log keeps them beside the value "
        "replaced. Dates use set_item_date. Report each field's outcome to the person. "
        f"{_DUE_AND_TARGET} {_NO_FIGURES} {_SAY_FIRST} {_SOURCE} {_REFUSED} "
        f"{_UNDO_LINK}",
        WRITE,
        UpdateArgs,
        _update,
        effect="changes",
    ),
    _tool(
        "add_item",
        "Add an item: it lands open at once. A project or decision with no "
        "owner_person_id in fields is owned by the person this token acts for. Tell "
        "the person what you added. "
        f"{_DUE_AND_TARGET} {_NO_FIGURES} {_WRITE}",
        WRITE,
        CreateArgs,
        _create,
        effect="adds",
    ),
    _tool(
        "set_item_date",
        "Set, move, or clear one of an item's dates (start, finish, booked, started), "
        "with the source that states it. Applies at once; pass expect with the date "
        f"you read, which the change log keeps. {_WRITE}",
        WRITE,
        DateArgs,
        _date,
        effect="changes",
    ),
    _tool(
        "choose_option",
        "Record a decision's choice, when a person asks you to: the chosen options are "
        "decided, the others and their unstarted work are dropped, and the decision "
        "lands Final, whatever its decider rule: the person who asked is the source. "
        "A decision with no "
        "options takes outcome in words. Applies at once; the decision's owner can "
        "undo it on the Home page, which reopens the decision. Tell the person the "
        f"status it landed at. {_TITLES} {_WRITE}",
        WRITE,
        ChooseArgs,
        _choose,
        effect="changes",
    ),
    _tool(
        "reopen_decision",
        "Reopen a decided or final decision, only when an owner (one of the two people "
        "of the household) asks for it in their own words. Never reopen one on your "
        "own view, for a flag, or to get past a refusal: ask the person instead. why "
        "quotes the owner's words. The decision and its options are open again, and so is dropped "
        "work under the options that never started; the outcome text stays, and what "
        "waits on the decision waits again. A dry run lists the options and work that "
        "would open (reopened): show it to the person first. Applies at once; one Undo "
        "on the review page takes the whole reopening back, unless the decision or what "
        f"is under it has changed since. {_TITLES} {_WRITE}",
        WRITE,
        ReopenArgs,
        _reopen,
        effect="changes",
    ),
    _tool(
        "add_blocker",
        f"Record that one item blocks another, as a source states. {_WRITE}",
        WRITE,
        BlockerArgs,
        _blocker,
        effect="adds",
    ),
    _tool(
        "end_blocker",
        "End a blocker, so that one item no longer waits on another: a link made in "
        "error, or work that a source or a person says need not wait. A blocker that is "
        "done, dropped, or decided already blocks nothing, so it seldom needs ending. "
        "An item also waits on what blocks the items above it: end that blocker on the "
        "item that has it (get_item lists each item's own under blocked_by). Applies at "
        "once; ended is false, and nothing changes, when blocker does not block the "
        f"item itself. {_WRITE}",
        WRITE,
        BlockerArgs,
        _end_blocker,
        effect="changes",
    ),
    _tool(
        "file_capture",
        "File one open capture of the person this token acts for, in one write: onto "
        "an existing item (item), or as a new item (type, title, and parent but for a "
        "project), which lands open. The capture is the "
        "source: its words go on the item's history and it is marked filed with the "
        "item. A capture already filed or dismissed, or another person's, is refused. "
        f"{_NO_FIGURES} {_SAY_FIRST} {_REFUSED} {_UNDO_LINK}",
        WRITE,
        FileCaptureArgs,
        _file_capture,
        effect="adds",
    ),
    _tool(
        "set_party",
        "Add a party (a person, firm, agency, group, or agent) a source names, or change "
        "one: its name, other names, kind, the group it is a member of, trade, "
        "license, the party to reach it through (reach_by), the party that referred "
        "it (referred_by), or the household person it is (person_id). Leave out "
        "party to add one with a name and kind; give party (its id, name, or other "
        "name) to change the fields you name. Applies at once. A name another party "
        "already holds is refused with that party's id: change that one instead. The "
        "reply gives the party's id, which doer_party_id and waiting_on_party_id take. "
        f"{_WRITE}",
        WRITE,
        PartyArgs,
        _set_party,
        effect="changes",
    ),
    _tool(
        "merge_party",
        "Merge two entries of one person or firm: party, the duplicate, is retired into "
        "into, which stays. Every item and party that names the duplicate (doer, "
        "waiting on, firm due set by, member of, reach by, referred by) names the kept "
        "one, done work included. The kept one takes the duplicate's names as other "
        "names, and its value for each field it has blank; where both have a value, the "
        "kept one's stays and not_carried lists the other. Two people of the household "
        "are refused, as is a group that would be inside itself. A dry run lists what "
        "would move: show it to the person first. Applies at once; one Undo takes the "
        f"whole merge back, unless something it moved has changed since. {_WRITE}",
        WRITE,
        MergePartyArgs,
        _merge_party,
        effect="changes",
    ),
    _tool(
        "set_place",
        "Add a place a source names, or change one: its name, other names, the place "
        "it is part of, or the plan area its work counts toward (area_key). Leave out "
        "place to add one with a name; give place (its "
        "id, name, or other name) to change the fields you name. Applies at once. A "
        f"name another place already holds is refused with that place's id. {_WRITE}",
        WRITE,
        PlaceArgs,
        _set_place,
        effect="changes",
    ),
    _tool(
        "add_item_place",
        "Put an item at a place (its id, name, or other name), as a source states. "
        f"Applies at once; an item already there adds nothing. {_WRITE}",
        WRITE,
        ItemPlaceArgs,
        _item_place(end=False),
        effect="adds",
    ),
    _tool(
        "end_item_place",
        "End an item at a place (its id, name, or other name), as a source states. "
        f"Applies at once; an item not there changes nothing. {_WRITE}",
        WRITE,
        ItemPlaceArgs,
        _item_place(end=True),
        effect="changes",
    ),
    _tool(
        "explain_joint_paybacks",
        "How couplefins counts a home purchase that a person paid from their own card, "
        "account, or cash and the joint account pays back: what each row does to "
        "spending, to what the two people owe each other, to what the joint account "
        "owes, and to ownership; how to record one; and the known gaps. Read it before "
        "you answer a question about such a purchase or payback. It is the rules, not "
        "anyone's amounts, which these tools can't see: for those, send the person to "
        "Ownership and Transactions in couplefins.",
        READ,
        NoArgs,
        _explain_joint_paybacks,
    ),
    _tool(
        "list_phases",
        "The phases of the household's work in order (by position), each with its id "
        "and optional start and end dates (starts_on, ends_on). A project names its "
        "phase in search_items and get_item.",
        READ,
        NoArgs,
        _list_phases,
    ),
    _tool(
        "set_phase",
        "Add a phase, or change one: its name, its position in the order, or the "
        "days it starts and ends (an end before the start is refused). Leave out phase to add one with a name and position; give phase (its "
        "id or name) to change the fields you name. Applies at once. A name another "
        "phase already holds is refused with that phase's id. A phase is never "
        f"removed. {_WRITE}",
        WRITE,
        PhaseArgs,
        _set_phase,
        effect="changes",
    ),
    _tool(
        "move_item",
        "Move an item under another parent, or change its type (a project has no "
        "parent; every other item has one). The item keeps its ref and status. "
        "Applies at once, on any item, whoever owns it. What no longer fits is "
        "cleared, each as a recorded change: a decision's pick off any other type, "
        "an owner off a task or option, and a phase and priority off anything but "
        "a project. It goes last in its new "
        "group. A step made a project or decision keeps "
        "its owner, else the person this token acts for owns it. A done item never "
        f"becomes a decision or option. {_TITLES} {_WRITE}",
        WRITE,
        MoveArgs,
        _move,
        effect="changes",
    ),
    _tool(
        "apply_batch",
        "Put projects and steps in order in one write: phases (set_phase), moves "
        "(move_item), merges (merge_item: item closes Merged into into, "
        "which stays), and an item's phase, priority, or position (update_item "
        "with only those fields). To set a group's order, send its items in that order "
        "with positions 0, 1, 2. All or nothing in one transaction: if one is "
        "refused, none is kept, and the error names it as changes.<index>. No other "
        "kind or field is taken. Each change applies at once, as move_item and "
        "update_item do. A dry run reports each change's result. The reply gives "
        "batch, the id undo_batch takes to take the whole batch back; "
        "each item's part also undoes on its owner's review page. "
        f"{_TITLES} {_WRITE}",
        WRITE,
        BatchArgs,
        _batch,
        effect="changes",
    ),
    _tool(
        "delete_item",
        "Delete an item for good, only when a person asks in their own words: one "
        "that never should have been there. To record a change of mind, set status "
        "dropped with update_item instead. The item goes with every item under it "
        "and every trace of them: dates, blockers, places, and history. A capture "
        "filed onto one goes back to its person's open captures. Nothing undoes it "
        "and its ref is never used again. Refused while an item that stays is merged "
        "into one, replaces one, or names one as its fallback. A dry run lists what "
        "would go (under): show it to the person first. "
        f"{_TITLES} {_SAY_FIRST} {_SOURCE} {_REFUSED}",
        WRITE,
        DeleteArgs,
        _delete,
        effect="changes",
    ),
    _tool(
        "undo_batch",
        "Take back a whole apply_batch by the batch id it answered, all or nothing, "
        "in one transaction: every item gets back its place in its group, type, "
        "parent, owner, pick, phase, and priority, a merged item is unmerged, and a "
        "phase gets back the fields the batch changed. A phase the batch added "
        "stays, listed under left. If anything the batch set holds another value "
        "now, nothing is undone and the refusal names each such field with both "
        "values; a position moved since does not count. Any agent-write token may "
        f"take back any agent's batch. {_TITLES} {_WRITE}",
        WRITE,
        UndoBatchArgs,
        _undo_batch,
        effect="changes",
    ),
)


def tools_for(scopes: tuple[str, ...]) -> list[AgentTool]:
    """The tools a token's scopes allow, as Atlassian's MCP server filters its list."""
    return [t for t in AGENT_TOOLS if t.scope in scopes]
