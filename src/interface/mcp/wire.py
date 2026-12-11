"""The MCP wire shapes both servers share: a tool's listing and a call's result."""

from collections.abc import Awaitable, Callable, Mapping
import json
from typing import cast

from mcp_types import CallToolResult, TextContent, Tool, ToolAnnotations
from structlog.stdlib import get_logger

from src.application.chat.user_data import strip_user_data
from src.domain.exceptions import DomainError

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


async def call(
    name: str, run: Callable[[], Awaitable[object]], **log: object
) -> CallToolResult:
    """Run one tool call and answer in band.

    A domain error comes back as an error result the client's model can act
    on. Any other error is logged and answered in band too, so a bug never
    ends a long-lived session. The ``<user_data>`` tags are the chat model's
    injection guard: an MCP client is not taught them, so they are stripped.
    """
    try:
        return result(strip_user_data(await run()))
    except DomainError as e:
        return result(strip_user_data({"error": str(e)}), is_error=True)
    except Exception:
        logger.exception("mcp_tool_call_failed", tool=name, **log)
        return result({"error": f"Internal error in {name}"}, is_error=True)
