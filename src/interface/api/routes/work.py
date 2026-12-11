"""``/api/v1/work``: the Work pages, on a person's session."""

from collections.abc import Awaitable, Callable
from typing import Annotated, cast
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.money.snapshots import (
    area_trends,
    area_view,
    cost_lines_for,
)
from src.application.use_cases.work.decisions import (
    ChooseOptionsCommand,
    ChooseOptionsUseCase,
    ConfirmDecisionUseCase,
    DecisionActionCommand,
    ReopenDecisionUseCase,
)
from src.application.use_cases.work.first_view import first_view
from src.application.use_cases.work.held import (
    SettleChangeUseCase,
    SettleCommand,
    UndoChangeUseCase,
    UndoCommand,
    agent_changes_for,
    held_for,
)
from src.application.use_cases.work.items import (
    CreateItemCommand,
    CreateItemUseCase,
    MergeItemsCommand,
    MergeItemsUseCase,
    MoveItemCommand,
    MoveItemUseCase,
    UpdateItemCommand,
    UpdateItemUseCase,
)
from src.application.use_cases.work.links import (
    AddItemPlaceUseCase,
    AddLinkCommand,
    AddLinkUseCase,
    EndItemPlaceUseCase,
    EndLinkCommand,
    EndLinkUseCase,
    ItemPlaceCommand,
    SetDateCommand,
    SetDateUseCase,
)
from src.application.use_cases.work.notices import (
    DismissCaptureCommand,
    DismissCaptureUseCase,
    FileCaptureCommand,
    FileCaptureUseCase,
)
from src.application.use_cases.work.priority_lists import (
    CreatePriorityListCommand,
    CreatePriorityListUseCase,
    StepInput,
    list_priority_lists,
)
from src.application.use_cases.work.reads import read_tracker, record_history
from src.application.use_cases.work.records import (
    CreatePartyCommand,
    CreatePartyUseCase,
    CreatePlaceCommand,
    CreatePlaceUseCase,
    UpdatePartyCommand,
    UpdatePartyUseCase,
    UpdatePlaceCommand,
    UpdatePlaceUseCase,
)
from src.domain.entities.person import Person
from src.domain.entities.work import DateKind
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import get_current_user
from src.interface.api.schemas.money import (
    AreaTrendResponse,
    AreaViewResponse,
    CostLinesResponse,
)
from src.interface.api.schemas.work import (
    AddLinkRequest,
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
    SetDateRequest,
    SettleRequest,
    TrackerResponse,
    UndoResponse,
    UpdateItemRequest,
    UpdatePartyRequest,
    UpdatePlaceRequest,
)

router = APIRouter(tags=["work"])
type CurrentUser = Annotated[Person, Depends(get_current_user)]


@router.get("/work/priority-lists")
async def get_priority_lists(_user: CurrentUser) -> list[PriorityListResponse]:
    """Every priority list, newest first; the first is the one that orders the first view."""
    lists = await execute_use_case(list_priority_lists)
    return [PriorityListResponse.from_domain(lst) for lst in lists]


@router.post("/work/priority-lists", status_code=201)
async def create_priority_list(
    body: CreatePriorityListRequest, user: CurrentUser
) -> PriorityListResponse:
    command = CreatePriorityListCommand(
        writer_person_id=user.id,
        steps=[StepInput(text=s.text, item_ids=tuple(s.item_ids)) for s in body.steps],
        ctx=WriteContext(actor=Actor.person(user.id), why="Wrote a new priority list"),
    )
    created = await execute_use_case(
        lambda uow: CreatePriorityListUseCase().execute(command, uow)
    )
    event_bus.broadcast("work")
    return PriorityListResponse.from_domain(created)


def _ctx(user: Person, why: str) -> WriteContext:
    return WriteContext(actor=Actor.person(user.id), why=why)


def _sent(model: BaseModel) -> dict[str, object]:
    """The fields the request sent, lists as tuples."""
    sent = cast(dict[str, object], model.model_dump(exclude_unset=True))
    return {
        k: tuple(cast(list[str], v)) if isinstance(v, list) else v
        for k, v in sent.items()
    }


async def _run[T](use_case: Callable[[UnitOfWorkProtocol], Awaitable[T]]) -> T:
    result = await execute_use_case(use_case)
    event_bus.broadcast("work")
    return result


@router.get("/work")
async def get_first_view(user: CurrentUser) -> FirstViewResponse:
    """The first view for the person reading it, with every line of each section."""
    view = await execute_use_case(
        lambda uow: first_view(uow, user.id, section_limit=None)
    )
    return FirstViewResponse.from_domain(view)


@router.get("/work/tracker")
async def get_tracker(_user: CurrentUser) -> TrackerResponse:
    """Every current item with its computed state, links, parties, and places."""
    return TrackerResponse.from_read(await execute_use_case(read_tracker))


@router.get("/work/records/{record_id}/history")
async def get_history(record_id: UUID, _user: CurrentUser) -> list[ChangeResponse]:
    changes = await execute_use_case(lambda uow: record_history(uow, record_id))
    return [ChangeResponse.from_domain(c) for c in changes]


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
    return (await _run(lambda uow: CreateItemUseCase().execute(command, uow))).id


@router.patch("/work/items/{item_id}")
async def update_item(
    item_id: UUID, body: UpdateItemRequest, user: CurrentUser
) -> UUID:
    command = UpdateItemCommand(
        item_id=item_id,
        changes=_sent(body.changes),
        expect=body.expect,
        ctx=_ctx(user, body.why),
    )
    return (await _run(lambda uow: UpdateItemUseCase().execute(command, uow))).id


@router.post("/work/items/{item_id}/move")
async def move_item(item_id: UUID, body: MoveItemRequest, user: CurrentUser) -> UUID:
    command = MoveItemCommand(
        item_id=item_id,
        type=body.type,
        parent_id=body.parent_id,
        pick=body.pick,
        ctx=_ctx(user, body.why),
    )
    return (await _run(lambda uow: MoveItemUseCase().execute(command, uow))).id


@router.post("/work/items/{item_id}/merge")
async def merge_item(item_id: UUID, body: MergeItemRequest, user: CurrentUser) -> UUID:
    command = MergeItemsCommand(
        absorbed_id=item_id, survivor_id=body.into_id, ctx=_ctx(user, body.why)
    )
    return (await _run(lambda uow: MergeItemsUseCase().execute(command, uow))).id


@router.post("/work/items/{item_id}/links", status_code=201)
async def add_link(item_id: UUID, body: AddLinkRequest, user: CurrentUser) -> UUID:
    command = AddLinkCommand(
        item_id=item_id, blocker_id=body.blocker_id, ctx=_ctx(user, body.why)
    )
    return (await _run(lambda uow: AddLinkUseCase().execute(command, uow))).id


@router.post("/work/links/{link_id}/end")
async def end_link(
    link_id: UUID, body: AddLinkRequest | None, user: CurrentUser
) -> UUID:
    why = body.why if body else "Ended the link"
    command = EndLinkCommand(link_id=link_id, ctx=_ctx(user, why))
    return (await _run(lambda uow: EndLinkUseCase().execute(command, uow))).id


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
    saved = await _run(lambda uow: SetDateUseCase().execute(command, uow))
    return ItemDateResponse(
        kind=saved.kind,
        value=saved.value,
        source=saved.source,
        confirmed_on=saved.confirmed_on,
    )


@router.post("/work/items/{item_id}/places", status_code=201)
async def add_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> UUID:
    command = ItemPlaceCommand(
        item_id=item_id, place_id=body.place_id, ctx=_ctx(user, body.why)
    )
    return (await _run(lambda uow: AddItemPlaceUseCase().execute(command, uow))).id


@router.post("/work/items/{item_id}/places/end")
async def end_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> None:
    command = ItemPlaceCommand(
        item_id=item_id, place_id=body.place_id, ctx=_ctx(user, body.why)
    )
    await _run(lambda uow: EndItemPlaceUseCase().execute(command, uow))


@router.post("/work/decisions/{decision_id}/choose")
async def choose_options(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    command = ChooseOptionsCommand(
        decision_id=decision_id,
        option_ids=tuple(body.option_ids),
        outcome=body.outcome,
        ctx=_ctx(user, body.why),
    )
    return (await _run(lambda uow: ChooseOptionsUseCase().execute(command, uow))).id


@router.post("/work/decisions/{decision_id}/confirm")
async def confirm_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    command = DecisionActionCommand(decision_id=decision_id, ctx=_ctx(user, body.why))
    return (await _run(lambda uow: ConfirmDecisionUseCase().execute(command, uow))).id


@router.post("/work/decisions/{decision_id}/reopen")
async def reopen_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    command = DecisionActionCommand(decision_id=decision_id, ctx=_ctx(user, body.why))
    return (await _run(lambda uow: ReopenDecisionUseCase().execute(command, uow))).id


@router.post("/work/parties", status_code=201)
async def create_party(body: CreatePartyRequest, user: CurrentUser) -> PartyResponse:
    command = CreatePartyCommand(
        name=body.name,
        kind=body.kind,
        fields=_sent(body.fields),
        ctx=_ctx(user, body.why),
    )
    party = await _run(lambda uow: CreatePartyUseCase().execute(command, uow))
    return PartyResponse.from_domain(party)


@router.patch("/work/parties/{party_id}")
async def update_party(
    party_id: UUID, body: UpdatePartyRequest, user: CurrentUser
) -> PartyResponse:
    command = UpdatePartyCommand(
        party_id=party_id, changes=_sent(body.changes), ctx=_ctx(user, body.why)
    )
    party = await _run(lambda uow: UpdatePartyUseCase().execute(command, uow))
    return PartyResponse.from_domain(party)


@router.post("/work/places", status_code=201)
async def create_place(body: CreatePlaceRequest, user: CurrentUser) -> PlaceResponse:
    command = CreatePlaceCommand(
        name=body.name, fields=_sent(body.fields), ctx=_ctx(user, body.why)
    )
    place = await _run(lambda uow: CreatePlaceUseCase().execute(command, uow))
    return PlaceResponse.from_domain(place)


@router.patch("/work/places/{place_id}")
async def update_place(
    place_id: UUID, body: UpdatePlaceRequest, user: CurrentUser
) -> PlaceResponse:
    command = UpdatePlaceCommand(
        place_id=place_id, changes=_sent(body.changes), ctx=_ctx(user, body.why)
    )
    place = await _run(lambda uow: UpdatePlaceUseCase().execute(command, uow))
    return PlaceResponse.from_domain(place)


@router.get("/work/held")
async def get_held(user: CurrentUser) -> list[ChangeResponse]:
    """Agent changes held for this person, newest first."""
    changes = await execute_use_case(lambda uow: held_for(uow, user.id))
    return [ChangeResponse.from_domain(c) for c in changes]


@router.post("/work/changes/{change_id}/settle")
async def settle_change(
    change_id: UUID, body: SettleRequest, user: CurrentUser
) -> ChangeResponse:
    why = "Applied a held change" if body.apply else "Refused a held change"
    command = SettleCommand(change_id=change_id, apply=body.apply, ctx=_ctx(user, why))
    settled = await _run(lambda uow: SettleChangeUseCase().execute(command, uow))
    return ChangeResponse.from_domain(settled)


@router.get("/work/agent-changes")
async def get_agent_changes(user: CurrentUser) -> list[ChangeResponse]:
    """Agent changes applied to items this person owns, newest first; each can be undone."""
    changes = await execute_use_case(lambda uow: agent_changes_for(uow, user.id))
    return [ChangeResponse.from_domain(c) for c in changes]


@router.post("/work/changes/{change_id}/undo")
async def undo_change(change_id: UUID, user: CurrentUser) -> UndoResponse:
    command = UndoCommand(
        change_id=change_id, ctx=_ctx(user, "Undid an agent's change")
    )
    result = await _run(lambda uow: UndoChangeUseCase().execute(command, uow))
    return UndoResponse(
        undone=result.undone,
        agent_value=result.agent_value,
        current_value=result.current_value,
        restored_value=result.restored_value,
    )


@router.get("/work/areas")
async def get_areas(_user: CurrentUser) -> AreaViewResponse:
    """Each area's figures from the plan model's newest snapshot, as of its date."""
    return AreaViewResponse.from_domain(await execute_use_case(area_view))


@router.get("/work/items/{item_id}/cost-lines")
async def get_cost_lines(item_id: UUID, _user: CurrentUser) -> CostLinesResponse:
    """An item's cost lines from the newest snapshot, with their sums."""
    view = await execute_use_case(lambda uow: cost_lines_for(uow, item_id))
    return CostLinesResponse.from_domain(view)


@router.post("/work/captures/{capture_id}/file", status_code=201)
async def file_capture(
    capture_id: UUID, body: FileCaptureRequest, user: CurrentUser
) -> UUID:
    """File a capture as a new item, open at once."""
    command = FileCaptureCommand(
        capture_id=capture_id,
        type=body.type,
        title=body.title,
        parent_id=body.parent_id,
        ctx=_ctx(user, body.why),
    )
    return (await _run(lambda uow: FileCaptureUseCase().execute(command, uow))).id


@router.post("/work/captures/{capture_id}/dismiss")
async def dismiss_capture(
    capture_id: UUID, body: DismissCaptureRequest, user: CurrentUser
) -> UUID:
    command = DismissCaptureCommand(
        capture_id=capture_id, reason=body.reason, ctx=_ctx(user, "Dismissed a capture")
    )
    return (await _run(lambda uow: DismissCaptureUseCase().execute(command, uow))).id


@router.get("/work/areas/trends")
async def get_area_trends(_user: CurrentUser) -> list[AreaTrendResponse]:
    """Each area's budget, committed, and forecast over the snapshot dates, with bands."""
    trends = await execute_use_case(area_trends)
    return [AreaTrendResponse.from_domain(t) for t in trends]
