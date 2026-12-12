import base64
import hashlib

from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.interface.api.security_headers import (
    SecurityHeadersMiddleware,
    content_security_policy,
    inline_script_hashes,
)

_PAGE = """<!doctype html><html><head>
<script>document.documentElement.classList.add('dark');</script>
<script type="module" src="/assets/index.js"></script>
</head><body></body></html>"""


def _sha256(text: str) -> str:
    return (
        "'sha256-"
        + base64.b64encode(hashlib.sha256(text.encode()).digest()).decode()
        + "'"
    )


def test_hashes_only_inline_scripts() -> None:
    assert inline_script_hashes(_PAGE) == [
        _sha256("document.documentElement.classList.add('dark');")
    ]


def test_policy_allows_the_hashed_script_and_refuses_framing() -> None:
    policy = content_security_policy(["'sha256-abc'"])
    assert "script-src 'self' 'sha256-abc'" in policy
    assert "frame-ancestors 'none'" in policy
    assert "'unsafe-inline'" not in policy.split("script-src")[1].split(";")[0]


def _client(*, https: bool) -> TestClient:
    app = FastAPI()
    app.add_middleware(SecurityHeadersMiddleware, script_hashes=[], https=https)

    @app.get("/ping")
    def ping() -> dict[str, bool]:
        return {"ok": True}

    return TestClient(app)


def test_every_response_gets_the_headers() -> None:
    response = _client(https=True).get("/ping")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "strict-origin-when-cross-origin"
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["strict-transport-security"].startswith("max-age=")


def test_no_hsts_over_plain_http() -> None:
    assert "strict-transport-security" not in _client(https=False).get("/ping").headers
