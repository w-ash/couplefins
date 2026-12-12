from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import TypeAdapter
from pydantic_core import ErrorDetails
from sqlalchemy.exc import IntegrityError
from structlog.stdlib import get_logger

from src.domain.exceptions import (
    AuthenticationError,
    ChatUnavailableError,
    DomainError,
    DuplicateError,
    ForbiddenError,
    InvariantViolationError,
    LoopError,
    MaxRoundsExceededError,
    NotFoundError,
    PeriodFinalizedError,
    RateLimitExceededError,
    ToolExecutionError,
    TrackerClosedError,
    TrackerOpenError,
    ValidationError,
)
from src.interface.api.schemas.ext import EXT_PREFIX

logger = get_logger()

_DOMAIN_ERROR_MAP: dict[type[DomainError], tuple[int, str]] = {
    NotFoundError: (404, "NOT_FOUND"),
    ValidationError: (422, "VALIDATION_ERROR"),
    DuplicateError: (409, "DUPLICATE_ERROR"),
    PeriodFinalizedError: (409, "PERIOD_FINALIZED"),
    AuthenticationError: (401, "AUTHENTICATION_ERROR"),
    ForbiddenError: (403, "FORBIDDEN"),
    RateLimitExceededError: (429, "RATE_LIMIT_EXCEEDED"),
    ChatUnavailableError: (503, "CHAT_UNAVAILABLE"),
    ToolExecutionError: (500, "TOOL_EXECUTION_ERROR"),
    MaxRoundsExceededError: (400, "MAX_ROUNDS_EXCEEDED"),
    TrackerClosedError: (409, "TRACKER_CLOSED"),
    TrackerOpenError: (409, "TRACKER_OPEN"),
    LoopError: (422, "LOOP"),
}

# The error code of each domain error, for faces that report codes without statuses.
DOMAIN_ERROR_CODES: dict[type[DomainError], str] = {
    exc_type: code for exc_type, (_, code) in _DOMAIN_ERROR_MAP.items()
}


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message}},
    )


async def _handle_domain_error(_: Request, exc: DomainError) -> JSONResponse:
    mapping = _DOMAIN_ERROR_MAP.get(type(exc))
    if mapping is None:
        return _error_response(500, "INTERNAL_ERROR", "An internal error occurred")
    status_code, error_code = mapping
    return _error_response(status_code, error_code, str(exc))


async def _handle_invariant_error(
    _: Request, exc: InvariantViolationError
) -> JSONResponse:
    logger.error("invariant_violation", detail=str(exc))
    return _error_response(
        500,
        "INVARIANT_VIOLATION",
        "A calculation integrity check failed. This is a bug — please check the server logs.",
    )


async def _handle_unhandled_error(_: Request, exc: Exception) -> JSONResponse:
    logger.error("unhandled_exception", exc_info=exc)
    return _error_response(500, "INTERNAL_ERROR", "An internal error occurred")


_ERRORS = TypeAdapter(list[ErrorDetails])


async def _handle_request_validation(
    request: Request, exc: RequestValidationError
) -> Response:
    """Answer an ext request that fails its schema in the ext error shape."""
    if not request.url.path.startswith(EXT_PREFIX):
        return await request_validation_exception_handler(request, exc)
    problems = (
        f"{'.'.join(str(part) for part in error['loc'][1:]) or error['loc'][0]}: "
        f"{error['msg']}"
        for error in _ERRORS.validate_python(exc.errors())
    )
    return _error_response(422, "VALIDATION_ERROR", "; ".join(problems))


# Plain words for the work tracker's named constraints, so a refused row says why.
_CONSTRAINT_MESSAGES: dict[str, str] = {
    "ck_work_items_parent": "A project has no parent, and every other item has one",
    "ck_work_items_owner": "An open project or decision needs an owner",
    "ck_work_items_owner_kind": "Only projects and decisions have an owner",
    "ck_work_items_firm_due": "A firm due names who set it and what a miss costs",
    "ck_work_items_waiting": "Waiting on someone needs the date they were asked",
    "ck_work_items_fallback": "A decision with a firm due needs a fallback option",
    "ck_work_items_pick": "A decision is pick one or pick any, and only a decision",
    "ck_tracker_changes_why": "Every change says why",
    "ck_tracker_changes_agent_source": "An agent's change names its source",
    "uq_work_links_active": "That link already exists",
    "work_item_former_ids_pkey": "That former ID is already in use",
}


async def _handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
    text = str(exc.orig)
    for name, message in _CONSTRAINT_MESSAGES.items():
        if name in text:
            return _error_response(422, "CONSTRAINT", message)
    logger.error("integrity_error", detail=text)
    return _error_response(
        409, "CONFLICT", "That change conflicts with a stored record"
    )


def register_error_handlers(app: FastAPI) -> None:
    for exc_type in _DOMAIN_ERROR_MAP:
        app.exception_handler(exc_type)(_handle_domain_error)
    app.exception_handler(InvariantViolationError)(_handle_invariant_error)
    app.exception_handler(IntegrityError)(_handle_integrity_error)
    app.exception_handler(RequestValidationError)(_handle_request_validation)
    app.exception_handler(Exception)(_handle_unhandled_error)
