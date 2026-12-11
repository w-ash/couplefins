"""Schemas for ``/api/ext/v1``: the versioned contract for jobs and agents.

Additive changes only within v1. Money is a decimal string.
"""

from datetime import datetime

from src.interface.api.schemas.types import Response


class TokenSelfResponse(Response):
    name: str
    role: str
    scopes: list[str]
    expires_at: datetime
