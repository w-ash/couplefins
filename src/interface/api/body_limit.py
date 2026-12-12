from collections.abc import Sequence
from typing import cast

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class BodyLimitMiddleware:
    """Refuse a request body over ``max_bytes`` on the given path prefixes (413).

    The body is read in full, up to the cap, before the route parses it, so an
    oversized body never reaches JSON parsing or validation.
    """

    def __init__(
        self, app: ASGIApp, *, prefixes: Sequence[str], max_bytes: int
    ) -> None:
        self._app = app
        self._prefixes = tuple(prefixes)
        self._max = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = cast(str, scope.get("path", ""))
        if scope["type"] != "http" or not path.startswith(self._prefixes):
            await self._app(scope, receive, send)
            return

        messages: list[Message] = []
        size = 0
        while True:
            message = await receive()
            messages.append(message)
            if message["type"] != "http.request":
                break
            size += len(cast(bytes, message.get("body", b"")))
            if size > self._max:
                await _too_large(self._max)(scope, receive, send)
                return
            if not message.get("more_body", False):
                break

        async def replay() -> Message:
            return messages.pop(0) if messages else await receive()

        await self._app(scope, replay, send)


def _too_large(max_bytes: int) -> JSONResponse:
    return JSONResponse(
        status_code=413,
        content={
            "error": {
                "code": "PAYLOAD_TOO_LARGE",
                "message": f"The request body is over {max_bytes} bytes",
            }
        },
    )
