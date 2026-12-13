"""``/api/v1/work``: the Work pages, on a person's session."""

from collections.abc import Awaitable, Callable
from typing import Concatenate, cast
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import (
    Actor,
    CreateItemCommand,
    WriteContext,
)
from src.application.use_cases.money.snapshots import (
    area_trends,
    area_view,
    cost_lines_for,
)
from src.application.use_cases.work import (
    decisions,
    held,
    items,
    links,
    notices,
    priority_lists,
    records,
    yes_to_all,
)
from src.application.use_cases.work.first_view import first_view, project_page
from src.application.use_cases.work.links import SetDateCommand
from src.application.use_cases.work.priority_lists import StepInput
from src.application.use_cases.work.reads import read_tracker, record_history
from src.domain.entities.person import Person
from src.domain.entities.work import DateKind
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import CurrentUser
from src.interface.api.schemas.money import (
    AreaTrendResponse,
    AreaViewResponse,
    CostLinesResponse,
)
from src.interface.api.schemas.work import (
    AddLinkRequest,
    AgentChangeResponse,
    AgentWaitingResponse,
    ChangeResponse,
    ChooseRequest,
    CreateItemRequest,
    CreatePartyRequest,
    CreatePlaceRequest,
    CreatePriorityListRequest,
    DismissCaptureRequest,
    FileCaptureRequest,
    FirstViewResponse,
    ItemDateResponse,
    ItemPlaceRequest,
    MergeItemRequest,
    MoveItemRequest,
    PartyResponse,
    PlaceResponse,
    PriorityListResponse,
    ProjectPageResponse,
    SetDateRequest,
    SettleRequest,
    TrackerResponse,
    UndoDoneResponse,
    UndoResponse,
    UpdateItemRequest,
    UpdatePartyRequest,
    UpdatePlaceRequest,
    WorkSummaryResponse,
    YesToAllRequest,
    YesToAllResponse,
)

router = APIRouter(tags=["work"])


@router.get("/work/priority-lists")
async def get_priority_lists(_user: CurrentUser) -> list[PriorityListResponse]:
    """Every priority list, newest first; the first is the one that orders the first view."""
    lists = await execute_use_case(priority_lists.list_priority_lists)
    return [PriorityListResponse.model_validate(lst) for lst in lists]


@router.post("/work/priority-lists", status_code=201)
async def create_priority_list(
    body: CreatePriorityListRequest, user: CurrentUser
) -> PriorityListResponse:
    created = await run_and_broadcast(
        priority_lists.create_priority_list,
        _ctx(user, "Wrote a new priority list"),
        user.id,
        [StepInput(text=s.text, item_ids=tuple(s.item_ids)) for s in body.steps],
    )
    return PriorityListResponse.model_validate(created)


def _ctx(user: Person, why: str) -> WriteContext:
    return WriteContext(actor=Actor.person(user.id), why=why)


def _sent(model: BaseModel) -> dict[str, object]:
    """The fields the request sent, lists as tuples."""
    sent = cast(dict[str, object], model.model_dump(exclude_unset=True))
    return {
        k: tuple(cast(list[str], v)) if isinstance(v, list) else v
        for k, v in sent.items()
    }


async def run_and_broadcast[**P, T](
    use_case: Callable[Concatenate[UnitOfWorkProtocol, P], Awaitable[T]],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> T:
    """Run a tracker write and tell open pages that the tracker changed."""
    result = await execute_use_case(use_case, *args, **kwargs)
    event_bus.broadcast("work")
    return result


@router.get("/work")
async def get_first_view(user: CurrentUser) -> FirstViewResponse:
    """The first view for the person reading it, with every line of each section."""
    view = await execute_use_case(first_view, user.id)
    return FirstViewResponse.from_domain(view)


@router.get("/work/summary")
async def get_work_summary(user: CurrentUser) -> WorkSummaryResponse:
    """The first view's Needs you, for the Home page: its count and its first line."""
    view = await execute_use_case(first_view, user.id)
    return WorkSummaryResponse.from_domain(view)


@router.get("/work/projects/{project_id}")
async def get_project_page(project_id: UUID, user: CurrentUser) -> ProjectPageResponse:
    """One project for the person reading it: its line, then its work as Next,
    Waiting, and settled."""
    read = await execute_use_case(read_tracker)
    return ProjectPageResponse.from_domain(project_page(read, user.id, project_id))


@router.get("/work/tracker")
async def get_tracker(_user: CurrentUser) -> TrackerResponse:
    """Every current item with its computed state, links, parties, and places."""
    return TrackerResponse.from_read(await execute_use_case(read_tracker))


@router.get("/work/records/{record_id}/history")
async def get_history(record_id: UUID, _user: CurrentUser) -> list[ChangeResponse]:
    changes = await execute_use_case(record_history, record_id)
    return [ChangeResponse.model_validate(c) for c in changes]


@router.post("/work/items", status_code=201)
async def create_item(body: CreateItemRequest, user: CurrentUser) -> UUID:
    command = CreateItemCommand(
        type=body.type,
        title=body.title,
        parent_id=body.parent_id,
        status=body.status,
        fields=_sent(body.fields),
        ctx=_ctx(user, body.why),
    )
    return (await run_and_broadcast(items.create_item, command)).id


@router.patch("/work/items/{item_id}")
async def update_item(
    item_id: UUID, body: UpdateItemRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    changes = _sent(body.changes)
    return (
        await run_and_broadcast(items.update_item, ctx, item_id, changes, body.expect)
    ).id


@router.post("/work/items/{item_id}/undo-done")
async def undo_done(item_id: UUID, user: CurrentUser) -> UndoDoneResponse:
    """Undo your own Done from this page. The status comes back unless the item
    changed since; then the undo is held for you with both values."""
    ctx = _ctx(user, "Undid a Done on the Work page")
    return UndoDoneResponse(
        state=await run_and_broadcast(notices.undo_done, ctx, item_id)
    )


@router.post("/work/items/{item_id}/move")
async def move_item(item_id: UUID, body: MoveItemRequest, user: CurrentUser) -> UUID:
    ctx = _ctx(user, body.why)
    moved = await run_and_broadcast(
        items.move_item, ctx, item_id, body.type, body.parent_id, body.pick
    )
    return moved.id


@router.post("/work/items/{item_id}/merge")
async def merge_item(item_id: UUID, body: MergeItemRequest, user: CurrentUser) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(items.merge_items, ctx, item_id, body.into_id)).id


@router.post("/work/items/{item_id}/links", status_code=201)
async def add_link(item_id: UUID, body: AddLinkRequest, user: CurrentUser) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(links.add_link, ctx, item_id, body.blocker_id)).id


@router.post("/work/links/{link_id}/end")
async def end_link(
    link_id: UUID, body: AddLinkRequest | None, user: CurrentUser
) -> UUID:
    why = body.why if body else "Ended the link"
    return (await run_and_broadcast(links.end_link, _ctx(user, why), link_id)).id


@router.put("/work/items/{item_id}/dates/{kind}")
async def set_date(
    item_id: UUID, kind: DateKind, body: SetDateRequest, user: CurrentUser
) -> ItemDateResponse:
    command = SetDateCommand(
        item_id=item_id,
        kind=kind,
        value=body.value,
        source=body.source,
        confirmed_on=body.confirmed_on,
        ctx=_ctx(user, body.why),
    )
    return ItemDateResponse.model_validate(
        await run_and_broadcast(links.set_date, command)
    )


@router.post("/work/items/{item_id}/places", status_code=201)
async def add_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (
        await run_and_broadcast(links.add_item_place, ctx, item_id, body.place_id)
    ).id


@router.post("/work/items/{item_id}/places/end")
async def end_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> None:
    await run_and_broadcast(
        links.end_item_place, _ctx(user, body.why), item_id, body.place_id
    )


@router.post("/work/decisions/{decision_id}/choose")
async def choose_options(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    decision = await run_and_broadcast(
        decisions.choose_options,
        _ctx(user, body.why),
        decision_id,
        tuple(body.option_ids),
        body.outcome,
    )
    return decision.id


@router.post("/work/decisions/{decision_id}/confirm")
async def confirm_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(decisions.confirm_decision, ctx, decision_id)).id


@router.post("/work/decisions/{decision_id}/reopen")
async def reopen_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(decisions.reopen_decision, ctx, decision_id)).id


@router.post("/work/parties", status_code=201)
async def create_party(body: CreatePartyRequest, user: CurrentUser) -> PartyResponse:
    party = await run_and_broadcast(
        records.create_party,
        _ctx(user, body.why),
        body.name,
        body.kind,
        _sent(body.fields),
    )
    return PartyResponse.model_validate(party)


@router.patch("/work/parties/{party_id}")
async def update_party(
    party_id: UUID, body: UpdatePartyRequest, user: CurrentUser
) -> PartyResponse:
    ctx = _ctx(user, body.why)
    party = await run_and_broadcast(
        records.update_party, ctx, party_id, _sent(body.changes)
    )
    return PartyResponse.model_validate(party)


@router.post("/work/places", status_code=201)
async def create_place(body: CreatePlaceRequest, user: CurrentUser) -> PlaceResponse:
    ctx = _ctx(user, body.why)
    place = await run_and_broadcast(
        records.create_place, ctx, body.name, _sent(body.fields)
    )
    return PlaceResponse.model_validate(place)


@router.patch("/work/places/{place_id}")
async def update_place(
    place_id: UUID, body: UpdatePlaceRequest, user: CurrentUser
) -> PlaceResponse:
    ctx = _ctx(user, body.why)
    place = await run_and_broadcast(
        records.update_place, ctx, place_id, _sent(body.changes)
    )
    return PlaceResponse.model_validate(place)


@router.get("/work/held")
async def get_held(user: CurrentUser) -> list[ChangeResponse]:
    """Agent changes held for this person, newest first."""
    changes = await execute_use_case(held.held_for, user.id)
    return [ChangeResponse.model_validate(c) for c in changes]


@router.post("/work/changes/{change_id}/settle")
async def settle_change(
    change_id: UUID, body: SettleRequest, user: CurrentUser
) -> ChangeResponse:
    why = "Applied a held change" if body.apply else "Refused a held change"
    settled = await run_and_broadcast(
        held.settle_change, _ctx(user, why), change_id, body.apply
    )
    return ChangeResponse.model_validate(settled)


@router.get("/work/review/agents")
async def get_waiting_by_agent(user: CurrentUser) -> list[AgentWaitingResponse]:
    """Per agent, how many Proposed items and held changes wait for this person."""
    waiting = await execute_use_case(yes_to_all.waiting_for, user.id)
    return [AgentWaitingResponse.of(w) for w in waiting if w.count]


@router.post("/work/review/yes-to-all")
async def say_yes_to_all(body: YesToAllRequest, user: CurrentUser) -> YesToAllResponse:
    """Say yes to everything one agent has waiting for this person, all or nothing."""
    ctx = _ctx(user, f"Said yes to all from {body.token_name}")
    said = await run_and_broadcast(yes_to_all.yes_to_all, ctx, body.token_name)
    return YesToAllResponse(said_yes=said)


@router.get("/work/agent-changes")
async def get_agent_changes(user: CurrentUser) -> list[AgentChangeResponse]:
    """Agent writes applied to items this person owns, newest first, each one change."""
    writes = await execute_use_case(held.agent_changes_for, user.id)
    return [AgentChangeResponse.of(w) for w in writes]


@router.post("/work/changes/{change_id}/undo")
async def undo_change(change_id: UUID, user: CurrentUser) -> UndoResponse:
    """Undo the write that made the change, unless anything it set moved since: an
    agent's write, or a person's filing or dismissal of a capture."""
    ctx = _ctx(user, "Undid a change")
    return UndoResponse(
        undone=await run_and_broadcast(held.undo_change, ctx, change_id)
    )


@router.get("/work/areas")
async def get_areas(_user: CurrentUser) -> AreaViewResponse:
    """Each area's figures from the plan model's newest snapshot, as of its date."""
    return AreaViewResponse.from_domain(await execute_use_case(area_view))


@router.get("/work/items/{item_id}/cost-lines")
async def get_cost_lines(item_id: UUID, _user: CurrentUser) -> CostLinesResponse:
    """An item's cost lines from the newest snapshot, with their sums."""
    view = await execute_use_case(cost_lines_for, item_id)
    return CostLinesResponse.from_domain(view)


@router.post("/work/captures/{capture_id}/file", status_code=201)
async def file_capture(
    capture_id: UUID, body: FileCaptureRequest, user: CurrentUser
) -> UUID:
    """File a capture, either person's, onto an item, or as a new item, open at once."""
    item = await run_and_broadcast(
        notices.file_capture, _ctx(user, body.why), capture_id, body.onto
    )
    return item.id


@router.post("/work/captures/{capture_id}/dismiss")
async def dismiss_capture(
    capture_id: UUID, body: DismissCaptureRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, "Dismissed a capture")
    return (
        await run_and_broadcast(notices.dismiss_capture, ctx, capture_id, body.reason)
    ).id


@router.get("/work/areas/trends")
async def get_area_trends(_user: CurrentUser) -> list[AreaTrendResponse]:
    """Each area's budget, committed, and forecast over the snapshot dates, with bands."""
    trends = await execute_use_case(area_trends)
    return [AreaTrendResponse.from_domain(t) for t in trends]
