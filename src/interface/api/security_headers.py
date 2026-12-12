import base64
from collections.abc import Sequence
import hashlib
from html.parser import HTMLParser

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class _InlineScripts(HTMLParser):
    """Collect the text of each <script> without a src attribute."""

    def __init__(self) -> None:
        super().__init__()
        self.bodies: list[str] = []
        self._inline = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._inline = tag == "script" and all(name != "src" for name, _ in attrs)
        if self._inline:
            self.bodies.append("")

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self._inline = False

    def handle_data(self, data: str) -> None:
        if self._inline:
            self.bodies[-1] += data


# The font stylesheets index.html links, and the font files they load.
_FONT_STYLES = "https://api.fontshare.com https://fonts.googleapis.com"
_FONT_FILES = "https://cdn.fontshare.com https://fonts.gstatic.com"

_HSTS = "max-age=31536000; includeSubDomains"


def inline_script_hashes(html: str) -> list[str]:
    """The CSP source of each inline script in a page, as 'sha256-...'."""
    parser = _InlineScripts()
    parser.feed(html)
    return [
        "'sha256-"
        + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
        + "'"
        for body in parser.bodies
    ]


def content_security_policy(script_hashes: Sequence[str]) -> str:
    script_src = " ".join(["'self'", *script_hashes])
    return "; ".join([
        "default-src 'self'",
        f"script-src {script_src}",
        # Charts and toasts set inline styles.
        f"style-src 'self' 'unsafe-inline' {_FONT_STYLES}",
        f"font-src 'self' data: {_FONT_FILES}",
        "img-src 'self' data: blob:",
        "connect-src 'self'",
        "object-src 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ])


class SecurityHeadersMiddleware:
    """Add browser security headers to every HTTP response.

    The policy covers the built page this app serves. Vite's dev server serves
    its own page, so development is not affected.
    """

    def __init__(
        self, app: ASGIApp, *, script_hashes: Sequence[str], https: bool
    ) -> None:
        self._app = app
        self._headers = {
            "Content-Security-Policy": content_security_policy(script_hashes),
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "strict-origin-when-cross-origin",
            "X-Frame-Options": "DENY",
        }
        if https:
            self._headers["Strict-Transport-Security"] = _HSTS

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                for name, value in self._headers.items():
                    headers.setdefault(name, value)
            await send(message)

        await self._app(scope, receive, send_with_headers)
