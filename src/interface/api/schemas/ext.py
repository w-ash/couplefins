"""Schemas for ``/api/ext/v1``: the versioned contract for jobs and agents.

Additive changes only within v1. Money is a decimal string.
"""

from datetime import datetime

from pydantic import BaseModel

from src.interface.api.schemas.types import Response

EXT_PREFIX = "/api/ext/v1"


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    """The body of every ext error."""

    error: ErrorDetail


class TokenSelfResponse(Response):
    name: str
    role: str
    scopes: list[str]
    expires_at: datetime
