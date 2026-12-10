"""The remote MCP endpoint for agents, at ``/mcp`` on the canonical host.

Each request carries an agent's service token in ``Authorization: Bearer cfns_...``;
a session cookie never authenticates here, and a token is never read from the URL. The
endpoint serves only the tracker tools the token's scopes allow, and every write runs
the same rules as the Work pages, records the token behind it, and refreshes open pages
through the app's event bus. The server is stateless (one fresh transport per request),
so it needs no session store and survives a deploy.

Built so OAuth fits later: one fixed URL (the OAuth audience), a 401 that carries
``WWW-Authenticate: Bearer`` (OAuth adds its metadata link there), principals resolved
in one place, and scope names that become the OAuth scopes.
"""

from collections.abc import AsyncGenerator, Mapping
from contextlib import asynccontextmanager
from contextvars import ContextVar
import json
from typing import Final, cast

from mcp.server.context import ServerRequestContext
from mcp.server.lowlevel import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp_types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    PaginatedRequestParams,
    TextContent,
    Tool,
    ToolAnnotations,
)
from starlette.types import Message, Receive, Scope, Send
from structlog.stdlib import get_logger

from src.application.chat.protocols import ToolContext
from src.application.runner import execute_use_case
from src.application.use_cases.list_persons import list_persons
from src.application.use_cases.service_tokens.authenticate import (
    AuthenticateTokenCommand,
    AuthenticateTokenUseCase,
    ServicePrincipal,
)
from src.domain.entities.person import Person
from src.domain.exceptions import AuthenticationError, DomainError, ToolExecutionError
from src.domain.service_tokens import EXPIRES_HEADER
from src.interface.mcp.agent_tools import AgentTool, tools_for
from src.interface.mcp.server import UnavailableLLM

logger = get_logger()

MCP_PATH: Final = "/mcp"
SERVER_NAME: Final = "couplefins-tracker"
_principal: ContextVar[ServicePrincipal | None] = ContextVar(
    "mcp_principal", default=None
)


def _to_tool(tool: AgentTool) -> Tool:
    return Tool(
        name=tool.name,
        description=str(tool.schema.get("description", "")),
        input_schema=dict(cast(Mapping[str, object], tool.schema["input_schema"])),
        annotations=ToolAnnotations(
            read_only_hint=not tool.writes,
            destructive_hint=False,
            idempotent_hint=not tool.writes,
            open_world_hint=False,
        ),
    )


def _result(payload: object, *, is_error: bool = False) -> CallToolResult:
    text = json.dumps(payload, ensure_ascii=False, default=str)
    return CallToolResult(
        content=[TextContent(type="text", text=text)], is_error=is_error
    )


def _current() -> ServicePrincipal:
    principal = _principal.get()
    if principal is None:
        raise ToolExecutionError("No token on this request")
    return principal


async def _list_tools(  # ruff: ignore[unused-async] (the SDK's handler protocol is async)
    _context: ServerRequestContext[object, PaginatedRequestParams],
    _params: PaginatedRequestParams,
) -> ListToolsResult:
    return ListToolsResult(tools=[_to_tool(t) for t in tools_for(_current().scopes)])


async def _call_tool(
    _context: ServerRequestContext[object, CallToolRequestParams],
    params: CallToolRequestParams,
) -> CallToolResult:
    principal = _current()
    known = {t.name: t for t in tools_for(("tracker:read", "tracker:write"))}
    tool = known.get(params.name)
    if tool is None:
        return _result({"error": f"Unknown tool: {params.name}"}, is_error=True)
    if tool.scope not in principal.scopes:
        return _result(
            {"error": f"This token lacks the {tool.scope} scope for {tool.name}"},
            is_error=True,
        )
    arguments: Mapping[str, object] = dict(params.arguments or {})
    try:
        persons = (await execute_use_case(list_persons)).persons
        acting = _acting(persons, principal)
        ctx = ToolContext(current_user=acting, persons=persons, llm=UnavailableLLM())
        return _result(await tool.handler(arguments, principal, ctx))
    except DomainError as e:
        return _result({"error": str(e)}, is_error=True)
    except Exception:
        logger.exception(
            "remote_mcp_tool_failed", tool=params.name, token_name=principal.name
        )
        return _result({"error": f"Internal error in {params.name}"}, is_error=True)


def _acting(persons: list[Person], principal: ServicePrincipal) -> Person:
    acting = next((p for p in persons if p.id == principal.for_person_id), None)
    if acting is None:
        raise ToolExecutionError("The person this token acts for was not found")
    return acting


def build_remote_server() -> Server[object]:
    server: Server[object] = Server(SERVER_NAME)
    server.add_request_handler("tools/list", PaginatedRequestParams, _list_tools)
    server.add_request_handler("tools/call", CallToolRequestParams, _call_tool)
    return server


async def _refuse(send: Send, message: str) -> None:
    body = json.dumps({
        "error": {"code": "AUTHENTICATION_ERROR", "message": message}
    }).encode()
    await send({
        "type": "http.response.start",
        "status": 401,
        "headers": [
            (b"content-type", b"application/json"),
            (b"www-authenticate", b'Bearer realm="couplefins", error="invalid_token"'),
        ],
    })
    await send({"type": "http.response.body", "body": body})


def _bearer(scope: Scope) -> str | None:
    headers = cast(list[tuple[bytes, bytes]], scope.get("headers", []))
    for key, value in headers:
        if key == b"authorization":
            text = value.decode("latin-1")
            kind, _, credential = text.partition(" ")
            if kind.lower() == "bearer" and credential.strip():
                return credential.strip()
    return None


class RemoteMcpApp:
    """ASGI app: authenticate the bearer token, then hand the request to the MCP server."""

    def __init__(self) -> None:
        self.manager = StreamableHTTPSessionManager(
            app=build_remote_server(), stateless=True, json_response=True
        )

    @asynccontextmanager
    async def lifespan(self) -> AsyncGenerator[None]:
        async with self.manager.run():
            yield

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        secret = _bearer(scope)
        if secret is None:
            await _refuse(send, "A bearer token is required")
            return
        try:
            principal = await execute_use_case(
                lambda uow: AuthenticateTokenUseCase().execute(
                    AuthenticateTokenCommand(secret=secret, route=MCP_PATH), uow
                )
            )
        except AuthenticationError as e:
            logger.warning("service_token_refused", route=MCP_PATH, reason=str(e))
            await _refuse(send, str(e))
            return
        if not principal.role.startswith("agent:"):
            await _refuse(send, "Only an agent token uses this endpoint")
            return
        scope.setdefault("state", {})["service_principal"] = principal

        async def send_with_expiry(message: Message) -> None:
            if message["type"] == "http.response.start" and principal.expiring_soon:
                headers = list(
                    cast(list[tuple[bytes, bytes]], message.get("headers") or [])
                )
                headers.append((
                    EXPIRES_HEADER.lower().encode(),
                    principal.expires_at.date().isoformat().encode(),
                ))
                message = {**message, "headers": headers}
            await send(message)

        token = _principal.set(principal)
        try:
            await self.manager.handle_request(scope, receive, send_with_expiry)
        finally:
            _principal.reset(token)
