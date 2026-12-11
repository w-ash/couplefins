"""``/api/ext/v1``: routes for service tokens only, each guarded by a declared scope.

A session cookie never authenticates here. A route that declares no scope refuses
every token (``refuse_undeclared_scope``).
"""

from datetime import UTC, date, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.money.snapshots import (
    PushSnapshotsCommand,
    PushSnapshotsUseCase,
)
from src.application.use_cases.read_api import (
    ReadLedgerYearCommand,
    ReadLedgerYearUseCase,
    ReadMetaUseCase,
    ReadTransactionsUseCase,
)
from src.application.use_cases.service_tokens.authenticate import ServicePrincipal
from src.application.use_cases.work.checks import run_checks
from src.application.use_cases.work.export import export_tracker, newest_change_id
from src.application.use_cases.work.import_batch import (
    IMPORTED,
    ImportBatchCommand,
    ImportBatchUseCase,
)
from src.application.use_cases.work.notices import (
    CaptureCommand,
    CaptureUseCase,
    TickCommand,
    TickKind,
    TickUseCase,
    compose_notices,
)
from src.domain.entities.work import OPEN_STATUSES
from src.infrastructure.events.event_bus import event_bus
from src.infrastructure.events.tracker_version import tracker_version
from src.interface.api.dependencies import (
    SELF_SCOPE,
    refuse_undeclared_scope,
    require_scope,
)
from src.interface.api.schemas.ext import TokenSelfResponse
from src.interface.api.schemas.money import SnapshotPushRequest, SnapshotPushResponse
from src.interface.api.schemas.read_api import (
    ReadBalancesResponse,
    ReadMetaResponse,
    ReadSettlementsResponse,
    ReadTransactionsQuery,
    ReadTransactionsResponse,
)
from src.interface.api.schemas.tracker_export import (
    CaptureRequest,
    CaptureResponse,
    ExportResponse,
    NoticeOut,
    NoticeSectionOut,
    NoticesResponse,
    OpenItemsResponse,
    TickRequest,
    TickResponse,
    VersionResponse,
)
from src.interface.api.schemas.tracker_ext import (
    ChecksResponse,
    ImportBatchRequest,
    ImportResponse,
)

EXT_PREFIX = "/api/ext/v1"

router = APIRouter(tags=["ext"], dependencies=[Depends(refuse_undeclared_scope)])

# The Read API's one scope, held by `reader` tokens.
FINANCE_READ = require_scope("finance:read")
type Year = Annotated[int, Query(ge=1, le=9999)]


@router.get("/token")
async def get_own_token(
    principal: Annotated[ServicePrincipal, Depends(require_scope(SELF_SCOPE))],
) -> TokenSelfResponse:
    """The calling token's name, role, scopes, and expiry, so a job can check itself."""
    return TokenSelfResponse.from_principal(principal)


@router.post("/tracker/import")
async def import_tracker_batch(
    body: ImportBatchRequest,
    principal: Annotated[ServicePrincipal, Depends(require_scope("import:write"))],
) -> ImportResponse:
    """Apply one import batch whole or not at all; the same batch again adds nothing."""
    ctx = WriteContext(
        actor=Actor.importer(principal.name, principal.role), why=IMPORTED
    )
    command = ImportBatchCommand(batch=body.to_domain(), ctx=ctx)
    result = await execute_use_case(
        lambda uow: ImportBatchUseCase().execute(command, uow)
    )
    if any(result.added.values()):
        event_bus.broadcast("work")
    return ImportResponse.from_domain(result)


@router.get("/tracker/checks")
async def get_tracker_checks(
    _principal: Annotated[ServicePrincipal, Depends(require_scope("tracker:read"))],
) -> ChecksResponse:
    """Counts, every link, loops, open work not under a project or unowned, former IDs."""
    checks = await execute_use_case(run_checks)
    return ChecksResponse.from_domain(checks)


@router.get("/tracker/version")
async def get_tracker_version(
    _principal: Annotated[ServicePrincipal, Depends(require_scope("tracker:read"))],
) -> VersionResponse:
    """The newest change's id, from memory: no database query once loaded."""
    if not tracker_version.loaded:
        tracker_version.set(await execute_use_case(newest_change_id))
    return VersionResponse(version=tracker_version.value)


@router.get("/tracker/export")
async def get_tracker_export(
    _principal: Annotated[ServicePrincipal, Depends(require_scope("tracker:read"))],
) -> ExportResponse:
    """Every current record, each item with its dates, and the changes apart."""
    return ExportResponse.build(await execute_use_case(export_tracker))


@router.get("/meta", dependencies=[Depends(FINANCE_READ)])
async def get_meta() -> ReadMetaResponse:
    """The API and app versions, the couple, and every account."""
    result = await execute_use_case(ReadMetaUseCase().execute)
    return ReadMetaResponse.from_result(result)


@router.get("/transactions", dependencies=[Depends(FINANCE_READ)])
async def get_transactions(
    query: Annotated[ReadTransactionsQuery, Query()],
) -> ReadTransactionsResponse:
    """Every row from `from` to `to`, both included, at most 366 days."""
    command = query.to_command()
    result = await execute_use_case(
        lambda uow: ReadTransactionsUseCase().execute(command, uow)
    )
    return ReadTransactionsResponse.from_result(result)


@router.get("/settlements", dependencies=[Depends(FINANCE_READ)])
async def get_settlements(year: Year) -> ReadSettlementsResponse:
    """The settlements with a portion in the year, as Settle Up lists them."""
    command = ReadLedgerYearCommand(year=year)
    result = await execute_use_case(
        lambda uow: ReadLedgerYearUseCase().execute(command, uow)
    )
    return ReadSettlementsResponse.from_result(result)


@router.get("/balances", dependencies=[Depends(FINANCE_READ)])
async def get_balances(year: Year) -> ReadBalancesResponse:
    """The year's months and total, direction-resolved as Settle Up shows them."""
    command = ReadLedgerYearCommand(year=year)
    result = await execute_use_case(
        lambda uow: ReadLedgerYearUseCase().execute(command, uow)
    )
    return ReadBalancesResponse.from_result(result)


@router.put("/money/snapshots")
async def put_money_snapshots(
    body: SnapshotPushRequest,
    _principal: Annotated[ServicePrincipal, Depends(require_scope("snapshots:write"))],
) -> SnapshotPushResponse:
    """One push of the plan model's figures, stored whole under its as_of."""
    command = PushSnapshotsCommand(
        as_of=body.as_of, areas=body.area_inputs(), lines=body.line_inputs()
    )
    result = await execute_use_case(
        lambda uow: PushSnapshotsUseCase().execute(command, uow)
    )
    event_bus.broadcast("work")
    return SnapshotPushResponse.from_domain(result)


@router.get("/tracker/notices")
async def get_tracker_notices(
    _principal: Annotated[ServicePrincipal, Depends(require_scope("notices:read"))],
    day: Annotated[date | None, Query(alias="date")] = None,
) -> NoticesResponse:
    """One notice per person for the day: firm dues first, then what only they can do."""
    when = day or datetime.now(UTC).date()
    notices = await execute_use_case(lambda uow: compose_notices(uow, when))
    return NoticesResponse(
        date=when,
        notices=[
            NoticeOut(
                person_id=n.person_id,
                name=n.name,
                sections=[
                    NoticeSectionOut(heading=s.heading, lines=list(s.lines))
                    for s in n.sections
                ],
            )
            for n in notices
        ],
    )


async def _tick(ref: str, body: TickRequest, kind: TickKind) -> TickResponse:
    command = TickCommand(
        event_id=body.event_id, person_id=body.person_id, ref=ref, kind=kind, at=body.at
    )
    reply = await execute_use_case(lambda uow: TickUseCase().execute(command, uow))
    event_bus.broadcast("work")
    return TickResponse(ref=reply.ref, status=reply.status, state=reply.state)


@router.post("/tracker/items/{ref}/done")
async def tick_item(
    ref: str,
    body: TickRequest,
    _principal: Annotated[ServicePrincipal, Depends(require_scope("notices:reply"))],
) -> TickResponse:
    """A tick on a person's phone: the item is done, as that person."""
    return await _tick(ref, body, "done")


@router.post("/tracker/items/{ref}/undone")
async def untick_item(
    ref: str,
    body: TickRequest,
    _principal: Annotated[ServicePrincipal, Depends(require_scope("notices:reply"))],
) -> TickResponse:
    """An untick: reverses that person's own tick, or is held when the item moved since."""
    return await _tick(ref, body, "undone")


@router.post("/tracker/captures")
async def capture(
    body: CaptureRequest,
    _principal: Annotated[ServicePrincipal, Depends(require_scope("notices:reply"))],
) -> CaptureResponse:
    """A thought captured on a phone, to file later."""
    command = CaptureCommand(
        event_id=body.event_id, person_id=body.person_id, text=body.text, at=body.at
    )
    saved = await execute_use_case(lambda uow: CaptureUseCase().execute(command, uow))
    event_bus.broadcast("work")
    return CaptureResponse(id=saved.id)


@router.get("/tracker/open-items")
async def get_open_items(
    _principal: Annotated[ServicePrincipal, Depends(require_scope("tracker:read"))],
) -> OpenItemsResponse:
    """Open items with what would show progress, for the morning check."""
    export = ExportResponse.build(await execute_use_case(export_tracker))
    return OpenItemsResponse(
        items=[i for i in export.items if i.status in OPEN_STATUSES]
    )
