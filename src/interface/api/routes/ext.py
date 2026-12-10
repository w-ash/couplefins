"""``/api/ext/v1``: routes for service tokens only, each guarded by a declared scope.

A session cookie never authenticates here. A route that declares no scope refuses
every token (``refuse_undeclared_scope``).
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.application.runner import execute_use_case
from src.application.use_cases._shared.tracker_writes import Actor, WriteContext
from src.application.use_cases.service_tokens.authenticate import ServicePrincipal
from src.application.use_cases.work.checks import run_checks
from src.application.use_cases.work.export import export_tracker, newest_change_id
from src.application.use_cases.work.import_batch import (
    IMPORTED,
    ImportBatchCommand,
    ImportBatchUseCase,
)
from src.infrastructure.events.event_bus import event_bus
from src.infrastructure.events.tracker_version import tracker_version
from src.interface.api.dependencies import (
    SELF_SCOPE,
    refuse_undeclared_scope,
    require_scope,
)
from src.interface.api.schemas.ext import TokenSelfResponse
from src.interface.api.schemas.tracker_export import ExportResponse, VersionResponse
from src.interface.api.schemas.tracker_ext import (
    ChecksResponse,
    ImportBatchRequest,
    ImportResponse,
)

EXT_PREFIX = "/api/ext/v1"

router = APIRouter(tags=["ext"], dependencies=[Depends(refuse_undeclared_scope)])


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
