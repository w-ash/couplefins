"""The MCP wire shapes both servers share: a tool's listing and a call's result."""

from collections.abc import Awaitable, Callable, Mapping
import json
from typing import cast

from mcp_types import CallToolResult, TextContent, Tool, ToolAnnotations
from pydantic import ValidationError as ArgumentsError
from structlog.stdlib import get_logger

from src.application.chat.user_data import strip_user_data
from src.domain.exceptions import DomainError
from src.interface.api.error_handling import DOMAIN_ERROR_CODES

logger = get_logger()


def to_tool(
    schema: Mapping[str, object],
    annotations: ToolAnnotations,
    extra_props: Mapping[str, object] | None = None,
) -> Tool:
    """The MCP listing of a tool schema, with any extra input properties."""
    input_schema = dict(cast(Mapping[str, object], schema["input_schema"]))
    if extra_props:
        properties = cast(Mapping[str, object], input_schema.get("properties") or {})
        input_schema["properties"] = {**properties, **extra_props}
    return Tool(
        name=str(schema["name"]),
        description=str(schema["description"]),
        input_schema=input_schema,
        annotations=annotations,
    )


def result(payload: object, *, is_error: bool = False) -> CallToolResult:
    """A payload as one JSON text block."""
    text = json.dumps(payload, ensure_ascii=False, default=str)
    return CallToolResult(
        content=[TextContent(type="text", text=text)], is_error=is_error
    )


def refused(code: str, message: str) -> CallToolResult:
    """A refusal in the ext API's error shape: ``{"error": {"code", "message"}}``."""
    return result(
        strip_user_data({"error": {"code": code, "message": message}}), is_error=True
    )


async def call(
    name: str, run: Callable[[], Awaitable[object]], **log: object
) -> CallToolResult:
    """Run one tool call and answer in band.

    A domain error, or arguments that fail the tool's schema (each failing field named
    by its path), comes back as an error result the client's model can act on, with
    the code the ext API gives. Any other error is logged and answered in band too, so
    a bug never ends a long-lived session. The ``<user_data>`` tags are the chat
    model's injection guard: an MCP client is not taught them, so they are stripped.
    """
    try:
        return result(strip_user_data(await run()))
    except DomainError as e:
        return refused(DOMAIN_ERROR_CODES.get(type(e), "INTERNAL_ERROR"), str(e))
    except ArgumentsError as e:
        problems = (
            f"{'.'.join(str(part) for part in error['loc']) or 'arguments'}: "
            f"{error['msg']}"
            for error in e.errors()
        )
        return refused("VALIDATION_ERROR", "; ".join(problems))
    except Exception:
        logger.exception("mcp_tool_call_failed", tool=name, **log)
        return refused("INTERNAL_ERROR", f"Internal error in {name}")
