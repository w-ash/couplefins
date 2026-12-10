"""Schemas for ``/api/ext/v1``: the versioned contract for jobs and agents.

Additive changes only within v1. Money is a decimal string.
"""

from datetime import datetime

from pydantic import BaseModel

from src.application.use_cases.service_tokens.authenticate import ServicePrincipal


class TokenSelfResponse(BaseModel):
    name: str
    role: str
    scopes: list[str]
    expires_at: datetime

    @classmethod
    def from_principal(cls, principal: ServicePrincipal) -> TokenSelfResponse:
        return cls(
            name=principal.name,
            role=principal.role,
            scopes=list(principal.scopes),
            expires_at=principal.expires_at,
        )
