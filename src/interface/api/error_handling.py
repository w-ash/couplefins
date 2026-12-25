from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from pydantic import TypeAdapter
from pydantic_core import ErrorDetails
from sqlalchemy.exc import IntegrityError
from structlog.stdlib import get_logger

from src.domain.exceptions import (
    ActionExpiredError,
    AuthenticationError,
    ChatUnavailableError,
    DomainError,
    DuplicateError,
    ForbiddenError,
    IncorrectPasswordError,
    InvariantViolationError,
    LoopError,
    MaxRoundsExceededError,
    NotFoundError,
    PeriodFinalizedError,
    RateLimitExceededError,
    ToolExecutionError,
    ValidationError,
)
from src.interface.api.schemas.home import LEAD_TIME_MAX

logger = get_logger()

_DOMAIN_ERROR_MAP: dict[type[DomainError], tuple[int, str]] = {
    NotFoundError: (404, "NOT_FOUND"),
    ValidationError: (422, "VALIDATION_ERROR"),
    DuplicateError: (409, "DUPLICATE_ERROR"),
    PeriodFinalizedError: (409, "PERIOD_FINALIZED"),
    AuthenticationError: (401, "AUTHENTICATION_ERROR"),
    ForbiddenError: (403, "FORBIDDEN"),
    IncorrectPasswordError: (403, "INCORRECT_PASSWORD"),
    RateLimitExceededError: (429, "RATE_LIMIT_EXCEEDED"),
    ChatUnavailableError: (503, "CHAT_UNAVAILABLE"),
    ActionExpiredError: (410, "ACTION_EXPIRED"),
    ToolExecutionError: (500, "TOOL_EXECUTION_ERROR"),
    MaxRoundsExceededError: (400, "MAX_ROUNDS_EXCEEDED"),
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


def _problem(error: ErrorDetails) -> str:
    """What is wrong with a request, as "path: reason"; in plain words alone where a
    person types the value: a name, a title, or a source too long, and a lead time."""
    match error["loc"][-1], error["type"]:
        case "name" | "title" | "source" as field, "string_too_long":
            most = error.get("ctx", {}).get("max_length")
            return f"A {field} has at most {most} characters"
        case "lead_time_days", _:
            return f"Lead time is a whole number of days, 0 to {LEAD_TIME_MAX}"
        case _:
            path = ".".join(str(part) for part in error["loc"][1:])
            return f"{path or error['loc'][0]}: {error['msg']}"


async def _handle_request_validation(
    _: Request, exc: RequestValidationError
) -> Response:
    """Answer a request that fails its schema in the app's error shape."""
    problems = map(_problem, _ERRORS.validate_python(exc.errors()))
    return _error_response(422, "VALIDATION_ERROR", "; ".join(problems))


# Plain words for the home records' named constraints, so a refused row says why.
_CONSTRAINT_MESSAGES: dict[str, str] = {
    "ck_items_parent": "A project has no parent, and every other item has one",
    "ck_items_owner": "An open project or decision needs an owner",
    "ck_items_owner_kind": "Only projects and decisions have an owner",
    "ck_items_firm_due": "A firm due names who set it",
    "ck_items_waiting": "Waiting on someone needs the date they were asked",
    "ck_items_fallback": "A decision with a firm due needs a fallback option",
    "ck_items_pick": "A decision is pick one or pick any, and only a decision",
    "ck_parties_merged_into": "A party merges into another party",
    "ck_changes_why": "Every change says why",
    "ck_changes_agent_source": "An agent's change names its source",
    "uq_item_blockers_active": "That blocker already exists",
    "item_former_ids_pkey": "That former ID is already in use",
}


def constraint_message(exc: IntegrityError) -> str | None:
    """The plain words for the constraint the database refused the row by, matched by
    exact name; None for any other constraint."""
    driver = getattr(exc.orig, "driver_exception", None)
    name: object = getattr(driver, "constraint_name", None)
    return _CONSTRAINT_MESSAGES.get(name) if isinstance(name, str) else None


async def _handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
    if (message := constraint_message(exc)) is not None:
        return _error_response(422, "CONSTRAINT", message)
    logger.error("integrity_error", detail=str(exc.orig))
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
