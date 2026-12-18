"""Low-level MCP server built from the shared tool registry.

Written against the beta low-level API of ``mcp`` / ``mcp-types`` v2
(stateless core):

- Types live in the separate ``mcp_types`` package (v2 removed
  ``mcp.types``): ``Tool``, ``ToolAnnotations``, ``TextContent``,
  ``CallToolResult``, ``ListToolsResult``, ``CallToolRequestParams``,
  ``PaginatedRequestParams``. ``Tool(input_schema=…)`` serialises to the
  ``inputSchema`` wire key; annotation fields serialise via alias.
- ``mcp.server.lowlevel.Server`` registers handlers via
  ``add_request_handler(method, params_type, handler)`` where the handler
  is ``async (ServerRequestContext, params) -> BaseModel | dict | None``.
- ``mcp.server.stdio.stdio_server()`` yields ``(read, write)`` streams;
  ``Server.run(...)`` owns the initialize handshake. stdout is the JSON-RPC
  channel — logging goes to stderr (``setup_logging(stdio=True)``).

The low-level ``Server`` (not the high-level ``MCPServer``) is deliberate:
couplefins' tools are data — a ``REGISTRY`` tuple carrying hand-built JSON
schemas — whereas ``MCPServer.add_tool(fn)`` infers a schema from a Python
function. Iterating the registry into ``list_tools``/``call_tool`` is the
faithful fit.

Identity: the acting person comes from the ``COUPLEFINS_MCP_PERSON`` env
var (a person name), resolved against the DB through a short-TTL cache —
couplefins' ``ToolContext`` carries a full ``Person`` plus the persons
list, not a bare id. Resolution failures surface as actionable tool errors.
"""

import time
from typing import Final

import anyio
from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp_types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    ToolAnnotations,
)
from structlog.stdlib import get_logger

from src.application.chat.persons import person_named
from src.application.chat.protocols import ToolContext
from src.application.chat.registry import REGISTRY, ToolSpec, execute_tool
from src.application.runner import execute_use_case
from src.application.use_cases.persons import list_persons
from src.domain.entities.person import Person
from src.domain.exceptions import ToolExecutionError
from src.interface.mcp.confirmation import (
    CONFIRM_FIELD,
    CONFIRM_TOKEN_FIELD,
    handle_write_call,
)
from src.interface.mcp.install import ENV_PERSON
from src.interface.mcp.wire import call, refused, to_tool

logger = get_logger()

SERVER_NAME = "couplefins"

# Optional properties injected into every exposed write tool's schema so a
# client can drive the two-phase confirmation in-band. The base schemas set
# additionalProperties: false, so these must be declared as real properties.
_CONFIRM_PROPERTIES: dict[str, object] = {
    CONFIRM_FIELD: {
        "type": "boolean",
        "description": (
            "Omit (or false) to preview the change and receive a confirm_token. "
            "Set true — with the confirm_token from that preview and the same "
            "arguments — to commit."
        ),
    },
    CONFIRM_TOKEN_FIELD: {
        "type": "string",
        "description": "The confirm_token returned by a prior preview call.",
    },
}


def mcp_annotations(spec: ToolSpec) -> ToolAnnotations:
    """Derive MCP tool annotations from the registry ``kind``.

    Fixed formula (annotations are untrusted client-side hints — mutation
    safety lives in the in-band confirmation gate, never here): reads are
    read-only and idempotent; writes are (blanket) destructive; couplefins
    acts only on the couple's own data, so the world is closed.
    """
    is_read = spec.kind == "read"
    return ToolAnnotations(
        read_only_hint=is_read,
        destructive_hint=spec.kind == "write",
        idempotent_hint=is_read,
        open_world_hint=False,
    )


# Reads and writes. Agentic tools belong to the chat's own loop, and home
# tools stay off this server: it acts as one named person, so an agent here
# would be recorded as that person and its writes would miss the web app's
# event bus. Agents reach the home records through the app's own endpoint.
EXPOSED: Final = {
    spec.name: spec
    for spec in REGISTRY
    if not spec.home_tool and spec.kind != "agentic"
}
# The registry is immutable for the process lifetime — build the wire-format
# tool list once, not on every tools/list request.
_MCP_TOOLS: Final = [
    to_tool(
        spec.schema,
        mcp_annotations(spec),
        _CONFIRM_PROPERTIES if spec.kind == "write" else None,
    )
    for spec in EXPOSED.values()
]


class _PersonsCache:
    """The persons list, refreshed at most once per TTL window.

    Per-call resolution kept the server stateless (a renamed person is
    picked up without a restart), but with the Neon pooler endpoint the
    engine uses NullPool — every ``execute_use_case`` opens a fresh TLS
    connection, so an uncached lookup taxed every tool call with a remote
    connection handshake. A short TTL keeps both properties: renames land
    within a minute, and back-to-back tool calls pay the lookup once.
    Failures are never cached — an exception leaves the stale-at marker
    untouched, so the next call retries.
    """

    _TTL_SECONDS = 60.0

    def __init__(self) -> None:
        self._loaded_at: float | None = None
        self._persons: list[Person] = []
        self._refresh_lock = anyio.Lock()

    def _fresh(self) -> bool:
        return (
            self._loaded_at is not None
            and time.monotonic() - self._loaded_at < self._TTL_SECONDS
        )

    async def get(self) -> list[Person]:
        if self._fresh():
            return self._persons
        # The SDK dispatches each request in its own task; double-checked
        # locking collapses a stale-TTL burst into one remote fetch.
        async with self._refresh_lock:
            if not self._fresh():
                self._persons = await execute_use_case(list_persons)
                # An empty couple (pre-setup) is never cached: the next call
                # retries so setup completing in the web app lands
                # immediately instead of after a full TTL.
                if self._persons:
                    self._loaded_at = time.monotonic()
        return self._persons


_persons_cache = _PersonsCache()


async def _resolve_context(person_name: str) -> ToolContext:
    """Resolve the acting person (by name, case-insensitive) from the DB."""
    persons = await _persons_cache.get()
    try:
        match = person_named(persons, person_name)
    except ToolExecutionError as e:
        raise ToolExecutionError(f"{e} (check {ENV_PERSON})") from e
    return ToolContext(current_user=match, persons=persons)


async def _handle_list_tools(
    _context: ServerRequestContext[object, PaginatedRequestParams],
    _params: PaginatedRequestParams,
) -> ListToolsResult:
    """Return every exposed tool. No pagination — the registry is small (~31)."""
    return ListToolsResult(tools=_MCP_TOOLS)


def _build_call_handler(person_name: str):
    """Bind the acting person name into the tools/call handler."""

    async def _handle_call_tool(
        _context: ServerRequestContext[object, CallToolRequestParams],
        params: CallToolRequestParams,
    ) -> CallToolResult:
        arguments: dict[str, object] = dict(params.arguments or {})
        spec = EXPOSED.get(params.name)
        if spec is None:
            return refused("NOT_FOUND", f"Unknown tool: {params.name}")

        async def run() -> dict[str, object]:
            ctx = await _resolve_context(person_name)
            if spec.kind == "write":
                return await handle_write_call(spec, arguments, ctx)
            return await execute_tool(spec.name, arguments, ctx)

        return await call(params.name, run)

    return _handle_call_tool


def build_server(person_name: str) -> Server[object]:
    """Assemble the MCP server acting as ``person_name`` (from the env)."""
    server: Server[object] = Server(SERVER_NAME)
    server.add_request_handler("tools/list", PaginatedRequestParams, _handle_list_tools)
    server.add_request_handler(
        "tools/call", CallToolRequestParams, _build_call_handler(person_name)
    )
    return server


async def serve_stdio(person_name: str) -> None:
    """Run the MCP server over stdio until the client disconnects."""
    server = build_server(person_name)
    logger.info(
        "mcp_server_start",
        person=person_name,
        tool_count=len(_MCP_TOOLS),
    )
    async with stdio_server() as (read_stream, write_stream):
        await server.run(
            read_stream, write_stream, server.create_initialization_options()
        )
