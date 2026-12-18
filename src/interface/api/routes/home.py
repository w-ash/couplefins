"""``/api/v1/home``: the Home pages, on a person's session."""

from collections.abc import Awaitable, Callable
from typing import Concatenate, cast
from uuid import UUID

from fastapi import APIRouter
from pydantic import BaseModel

from src.application.runner import collect_touched, execute_use_case
from src.application.use_cases._shared.home_writes import (
    Actor,
    CreateItemCommand,
    WriteContext,
)
from src.application.use_cases.home import (
    blockers,
    decisions,
    item_dates,
    item_places,
    items,
    notices,
    records,
    undo,
)
from src.application.use_cases.home.first_view import first_view, project_page
from src.application.use_cases.home.history import (
    agent_changes_in_words,
    history_in_words,
)
from src.application.use_cases.home.pages import home_summary
from src.application.use_cases.home.reads import read_home
from src.domain.entities.home import DateKind
from src.domain.entities.person import Person
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.infrastructure.events.event_bus import event_bus
from src.interface.api.dependencies import CurrentUser
from src.interface.api.schemas.home import (
    AddBlockerRequest,
    AgentChangeResponse,
    ChooseRequest,
    CreateItemRequest,
    CreatePartyRequest,
    CreatePlaceRequest,
    DismissCaptureRequest,
    FileCaptureRequest,
    FirstViewResponse,
    HistoryResponse,
    HomeResponse,
    HomeSummaryResponse,
    ItemDateResponse,
    ItemPlaceRequest,
    MergeItemRequest,
    MoveItemRequest,
    PartyResponse,
    PlaceResponse,
    ProjectPageResponse,
    SetDateRequest,
    UndoDoneResponse,
    UndoResponse,
    UpdateItemRequest,
    UpdatePartyRequest,
    UpdatePlaceRequest,
)

router = APIRouter(tags=["home"])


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
    """Run a home write and tell open pages that the home records changed."""
    with collect_touched() as touched:
        result = await execute_use_case(use_case, *args, **kwargs)
    event_bus.broadcast_home(touched)
    return result


@router.get("/home")
async def get_first_view(user: CurrentUser) -> FirstViewResponse:
    """The first view for the person reading it, with every line of each section."""
    view = await execute_use_case(first_view, user.id)
    return FirstViewResponse.from_domain(view)


@router.get("/home/summary")
async def get_home_summary(user: CurrentUser) -> HomeSummaryResponse:
    """The reader's Needs you, for the Dashboard's Home card: its count and its first
    line."""
    lines = await execute_use_case(home_summary, user.id)
    return HomeSummaryResponse.from_domain(lines)


@router.get("/home/projects/{project_id}/page")
async def get_project_page(project_id: UUID, user: CurrentUser) -> ProjectPageResponse:
    """One project for the person reading it: its line, then its work as Next,
    Waiting, and settled."""
    read = await execute_use_case(read_home)
    return ProjectPageResponse.from_domain(project_page(read, user.id, project_id))


@router.get("/home/all")
async def get_all(_user: CurrentUser) -> HomeResponse:
    """Every current item with its computed state, blockers, parties, and places."""
    return HomeResponse.from_read(await execute_use_case(read_home))


@router.get("/home/records/{record_id}/history")
async def get_history(record_id: UUID, _user: CurrentUser) -> HistoryResponse:
    """A record's changes in words, newest first."""
    history = await execute_use_case(history_in_words, record_id)
    return HistoryResponse.from_domain(history)


@router.post("/home/items", status_code=201)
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


@router.patch("/home/items/{item_id}")
async def update_item(
    item_id: UUID, body: UpdateItemRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    changes = _sent(body.changes)
    return (
        await run_and_broadcast(items.update_item, ctx, item_id, changes, body.expect)
    ).id


@router.post("/home/items/{item_id}/undo-done")
async def undo_done(item_id: UUID, user: CurrentUser) -> UndoDoneResponse:
    """Undo your own Done from this page: a done item reopens to the status it had
    before; any other item stays as it is."""
    ctx = _ctx(user, "Undid a Done on the Home page")
    item, reopened = await run_and_broadcast(notices.undo_done, ctx, item_id)
    return UndoDoneResponse(status=item.status, reopened=reopened)


@router.post("/home/items/{item_id}/move")
async def move_item(item_id: UUID, body: MoveItemRequest, user: CurrentUser) -> UUID:
    ctx = _ctx(user, body.why)
    moved = await run_and_broadcast(
        items.move_item, ctx, item_id, body.type, body.parent_id, body.pick
    )
    return moved.id


@router.post("/home/items/{item_id}/merge")
async def merge_item(item_id: UUID, body: MergeItemRequest, user: CurrentUser) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(items.merge_items, ctx, item_id, body.into_id)).id


@router.post("/home/items/{item_id}/blockers", status_code=201)
async def add_blocker(
    item_id: UUID, body: AddBlockerRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (
        await run_and_broadcast(blockers.add_blocker, ctx, item_id, body.blocker_id)
    ).id


@router.post("/home/blockers/{record_id}/end")
async def end_blocker(
    record_id: UUID, body: AddBlockerRequest | None, user: CurrentUser
) -> UUID:
    why = body.why if body else "Ended the blocker"
    return (
        await run_and_broadcast(blockers.end_blocker, _ctx(user, why), record_id)
    ).id


@router.put("/home/items/{item_id}/dates/{kind}")
async def set_date(
    item_id: UUID, kind: DateKind, body: SetDateRequest, user: CurrentUser
) -> ItemDateResponse:
    command = item_dates.SetDateCommand(
        item_id=item_id,
        kind=kind,
        value=body.value,
        source=body.source,
        confirmed_on=body.confirmed_on,
        ctx=_ctx(user, body.why),
    )
    return ItemDateResponse.model_validate(
        await run_and_broadcast(item_dates.set_date, command)
    )


@router.post("/home/items/{item_id}/places", status_code=201)
async def add_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (
        await run_and_broadcast(item_places.add_item_place, ctx, item_id, body.place_id)
    ).id


@router.post("/home/items/{item_id}/places/end")
async def end_item_place(
    item_id: UUID, body: ItemPlaceRequest, user: CurrentUser
) -> None:
    await run_and_broadcast(
        item_places.end_item_place, _ctx(user, body.why), item_id, body.place_id
    )


@router.post("/home/decisions/{decision_id}/choose")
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


@router.post("/home/decisions/{decision_id}/confirm")
async def confirm_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(decisions.confirm_decision, ctx, decision_id)).id


@router.post("/home/decisions/{decision_id}/reopen")
async def reopen_decision(
    decision_id: UUID, body: ChooseRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, body.why)
    return (await run_and_broadcast(decisions.reopen_decision, ctx, decision_id)).id


@router.post("/home/parties", status_code=201)
async def create_party(body: CreatePartyRequest, user: CurrentUser) -> PartyResponse:
    party = await run_and_broadcast(
        records.create_party,
        _ctx(user, body.why),
        body.name,
        body.kind,
        _sent(body.fields),
    )
    return PartyResponse.model_validate(party)


@router.patch("/home/parties/{party_id}")
async def update_party(
    party_id: UUID, body: UpdatePartyRequest, user: CurrentUser
) -> PartyResponse:
    ctx = _ctx(user, body.why)
    party = await run_and_broadcast(
        records.update_party, ctx, party_id, _sent(body.changes)
    )
    return PartyResponse.model_validate(party)


@router.post("/home/places", status_code=201)
async def create_place(body: CreatePlaceRequest, user: CurrentUser) -> PlaceResponse:
    ctx = _ctx(user, body.why)
    place = await run_and_broadcast(
        records.create_place, ctx, body.name, _sent(body.fields)
    )
    return PlaceResponse.model_validate(place)


@router.patch("/home/places/{place_id}")
async def update_place(
    place_id: UUID, body: UpdatePlaceRequest, user: CurrentUser
) -> PlaceResponse:
    ctx = _ctx(user, body.why)
    place = await run_and_broadcast(
        records.update_place, ctx, place_id, _sent(body.changes)
    )
    return PlaceResponse.model_validate(place)


@router.get("/home/agent-changes")
async def get_agent_changes(user: CurrentUser) -> list[AgentChangeResponse]:
    """Agent writes applied to items this person owns, newest first, each one change."""
    writes = await execute_use_case(agent_changes_in_words, user.id)
    return [AgentChangeResponse.of(w) for w in writes]


@router.post("/home/changes/{change_id}/undo")
async def undo_change(change_id: UUID, user: CurrentUser) -> UndoResponse:
    """Undo the write that made the change, unless anything it set moved since: an
    agent's write, or a person's filing or dismissal of a capture."""
    ctx = _ctx(user, "Undid a change")
    return UndoResponse(
        undone=await run_and_broadcast(undo.undo_change, ctx, change_id)
    )


@router.post("/home/captures/{capture_id}/file", status_code=201)
async def file_capture(
    capture_id: UUID, body: FileCaptureRequest, user: CurrentUser
) -> UUID:
    """File a capture, either person's, onto an item, or as a new item, open at once."""
    item = await run_and_broadcast(
        notices.file_capture, _ctx(user, body.why), capture_id, body.onto
    )
    return item.id


@router.post("/home/captures/{capture_id}/dismiss")
async def dismiss_capture(
    capture_id: UUID, body: DismissCaptureRequest, user: CurrentUser
) -> UUID:
    ctx = _ctx(user, "Dismissed a capture")
    return (
        await run_and_broadcast(notices.dismiss_capture, ctx, capture_id, body.reason)
    ).id
