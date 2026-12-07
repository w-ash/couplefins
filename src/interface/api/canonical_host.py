from typing import cast

from starlette.datastructures import Headers
from starlette.responses import RedirectResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from src.config.constants import AppConfig

# Fly's health checks reach the machine by its own address, not the public
# hostname. A redirect there would fail the check and the deploy.
_EXEMPT_PREFIX = f"{AppConfig.API_V1_PREFIX}/health"


class CanonicalHostMiddleware:
    """Redirect requests for any other hostname to the canonical host.

    The session cookie is host-only, so each hostname that serves the app
    holds a separate login. One hostname keeps one session.
    """

    def __init__(self, app: ASGIApp, host: str) -> None:
        self._app = app
        self._host = host.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = cast(str, scope.get("path", ""))
        if scope["type"] != "http" or path.startswith(_EXEMPT_PREFIX):
            await self._app(scope, receive, send)
            return

        hostname = Headers(scope=scope).get("host", "").split(":")[0].lower()
        if hostname == self._host:
            await self._app(scope, receive, send)
            return

        raw_path = cast(bytes, scope.get("raw_path") or path.encode()).decode("latin-1")
        query = cast(bytes, scope.get("query_string", b"")).decode("latin-1")
        url = f"https://{self._host}{raw_path}" + (f"?{query}" if query else "")
        await RedirectResponse(url, status_code=308)(scope, receive, send)
