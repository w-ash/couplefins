"""``/api/ext/v1``: routes for service tokens only, each guarded by a declared scope.

A session cookie never authenticates here. A route that declares no scope refuses
every token (``refuse_undeclared_scope``).
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases._shared.household_clock import household_date
from src.application.use_cases.home import notices
from src.application.use_cases.home.export import export_home, newest_change_id
from src.application.use_cases.home.notices import TickKind
from src.application.use_cases.money.snapshots import (
    PushSnapshotsCommand,
    push_snapshots,
)
from src.application.use_cases.read_api import (
    ReadLedgerYearCommand,
    ReadLedgerYearResult,
    read_ledger_year,
    read_meta,
    read_transactions,
)
from src.application.use_cases.service_tokens import ServicePrincipal
from src.infrastructure.events.home_version import home_version
from src.interface.api.dependencies import (
    SELF_SCOPE,
    refuse_undeclared_scope,
    require_scope,
)
from src.interface.api.routes.home import run_and_broadcast
from src.interface.api.schemas.ext import ErrorResponse, TokenSelfResponse
from src.interface.api.schemas.home_export import (
    CaptureRequest,
    CaptureResponse,
    ExportResponse,
    NoticesResponse,
    OpenItemsResponse,
    TickRequest,
    TickResponse,
    VersionResponse,
)
from src.interface.api.schemas.money import SnapshotPushRequest, SnapshotPushResponse
from src.interface.api.schemas.read_api import (
    ReadBalancesResponse,
    ReadMetaResponse,
    ReadSettlementsResponse,
    ReadTransactionsQuery,
    ReadTransactionsResponse,
)
from src.interface.api.schemas.types import Year

router = APIRouter(
    tags=["ext"],
    dependencies=[Depends(refuse_undeclared_scope)],
    responses={422: {"model": ErrorResponse, "description": "Refused"}},
)

# A route's first path segment names its scope's resource.
HOME_READ = require_scope("home:read")
MONEY_READ = require_scope("money:read")
NOTICES_REPLY = require_scope("notices:reply")


@router.get("/token")
async def get_own_token(
    principal: Annotated[ServicePrincipal, Depends(require_scope(SELF_SCOPE))],
) -> TokenSelfResponse:
    """The calling token's name, role, scopes, and expiry, so a job can check itself."""
    return TokenSelfResponse.model_validate(principal)


@router.get("/home/version", dependencies=[Depends(HOME_READ)])
async def get_home_version() -> VersionResponse:
    """The newest change's id, from memory: no database query once loaded."""
    if not home_version.loaded:
        home_version.set(await execute_use_case(newest_change_id))
    return VersionResponse(version=home_version.value)


@router.get("/home/export", dependencies=[Depends(require_scope("home:export"))])
async def get_home_export() -> ExportResponse:
    """Every current record, each item with its dates, and the changes apart. It holds
    both people's captures and the whole change log: an agent cannot read it."""
    return ExportResponse.build(await execute_use_case(export_home))


@router.get("/money/meta", dependencies=[Depends(MONEY_READ)])
async def get_money_meta() -> ReadMetaResponse:
    """The API and app versions, the couple, and every account."""
    result = await execute_use_case(read_meta)
    return ReadMetaResponse.from_result(result)


@router.get("/money/transactions", dependencies=[Depends(MONEY_READ)])
async def get_money_transactions(
    query: Annotated[ReadTransactionsQuery, Query()],
) -> ReadTransactionsResponse:
    """Every row from `from` to `to`, both included, at most 366 days."""
    rows = await execute_use_case(read_transactions, query.to_command())
    return ReadTransactionsResponse.from_rows(rows)


async def _ledger_year(year: int) -> ReadLedgerYearResult:
    return await execute_use_case(read_ledger_year, ReadLedgerYearCommand(year=year))


@router.get("/money/settlements", dependencies=[Depends(MONEY_READ)])
async def get_money_settlements(year: Year) -> ReadSettlementsResponse:
    """The settlements with a portion in the year, as Settle Up lists them."""
    return ReadSettlementsResponse.from_result(await _ledger_year(year))


@router.get("/money/balances", dependencies=[Depends(MONEY_READ)])
async def get_money_balances(year: Year) -> ReadBalancesResponse:
    """The year's months and total, direction-resolved as Settle Up shows them."""
    return ReadBalancesResponse.from_result(await _ledger_year(year))


@router.put("/money/snapshots", dependencies=[Depends(require_scope("money:write"))])
async def put_money_snapshots(body: SnapshotPushRequest) -> SnapshotPushResponse:
    """One push of the plan model's figures, stored whole under its as_of."""
    command = PushSnapshotsCommand(
        as_of=body.as_of, areas=body.area_inputs(), lines=body.line_inputs()
    )
    result = await run_and_broadcast(push_snapshots, command)
    return SnapshotPushResponse.from_domain(result)


@router.get("/notices", dependencies=[Depends(require_scope("notices:read"))])
async def get_notices(
    day: Annotated[date | None, Query(alias="date")] = None,
) -> NoticesResponse:
    """One notice per person for the day: what changed and what needs them, and their
    phone list."""
    when = day or household_date()
    composed = await execute_use_case(notices.compose_notices, when)
    return NoticesResponse.model_validate({"date": when, "notices": composed})


async def _tick(ref: str, body: TickRequest, kind: TickKind) -> TickResponse:
    reply = await run_and_broadcast(
        notices.tick, body.event_id, body.person_id, ref, kind, body.at
    )
    return TickResponse.model_validate(reply)


@router.post("/notices/items/{ref}/done", dependencies=[Depends(NOTICES_REPLY)])
async def tick_notice_item(
    ref: str,
    body: TickRequest,
) -> TickResponse:
    """A tick on a person's phone: the item is done, as that person."""
    return await _tick(ref, body, "done")


@router.post("/notices/items/{ref}/undone", dependencies=[Depends(NOTICES_REPLY)])
async def untick_notice_item(
    ref: str,
    body: TickRequest,
) -> TickResponse:
    """An untick: reopens a done item to its status before that person's tick."""
    return await _tick(ref, body, "undone")


@router.post("/notices/captures", dependencies=[Depends(NOTICES_REPLY)])
async def add_notice_capture(
    body: CaptureRequest,
) -> CaptureResponse:
    """A thought captured on a phone, to file later."""
    saved = await run_and_broadcast(
        notices.capture, body.event_id, body.person_id, body.text, body.at
    )
    return CaptureResponse(id=saved.id)


@router.get("/home/open-items", dependencies=[Depends(HOME_READ)])
async def get_home_open_items() -> OpenItemsResponse:
    """Open items with what would show progress, for the morning check."""
    return OpenItemsResponse.build(await execute_use_case(export_home))
