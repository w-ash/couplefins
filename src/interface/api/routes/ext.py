"""``/api/ext/v1``: routes for service tokens only, each guarded by a declared scope.

A session cookie never authenticates here. A route that declares no scope refuses
every token (``refuse_undeclared_scope``).
"""

from typing import Annotated

from fastapi import APIRouter, Depends

from src.application.use_cases.service_tokens.authenticate import ServicePrincipal
from src.interface.api.dependencies import (
    SELF_SCOPE,
    refuse_undeclared_scope,
    require_scope,
)
from src.interface.api.schemas.ext import TokenSelfResponse

EXT_PREFIX = "/api/ext/v1"

router = APIRouter(tags=["ext"], dependencies=[Depends(refuse_undeclared_scope)])


@router.get("/token")
async def get_own_token(
    principal: Annotated[ServicePrincipal, Depends(require_scope(SELF_SCOPE))],
) -> TokenSelfResponse:
    """The calling token's name, role, scopes, and expiry, so a job can check itself."""
    return TokenSelfResponse.from_principal(principal)
