from httpx import ASGITransport, AsyncClient
import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse
from starlette.routing import Route

from src.interface.api.canonical_host import CanonicalHostMiddleware


async def _ok(_request: object) -> PlainTextResponse:
    return PlainTextResponse("ok")


def _client(base_url: str) -> AsyncClient:
    app = Starlette(
        routes=[Route("/{path:path}", _ok, methods=["GET", "POST"])],
    )
    app.add_middleware(CanonicalHostMiddleware, host="couplefins.com")
    return AsyncClient(transport=ASGITransport(app=app), base_url=base_url)


async def test_canonical_host_is_served() -> None:
    async with _client("https://couplefins.com") as client:
        response = await client.get("/settle-up")
    assert response.status_code == 200


async def test_host_match_ignores_case_and_port() -> None:
    async with _client("https://CoupleFins.com:443") as client:
        response = await client.get("/")
    assert response.status_code == 200


@pytest.mark.parametrize(
    "base_url",
    ["https://couplefins.fly.dev", "https://www.couplefins.com"],
)
async def test_other_host_redirects_with_path_and_query(base_url: str) -> None:
    async with _client(base_url) as client:
        response = await client.get("/settle-up/2026?month=12&a=%2F")
    assert response.status_code == 308
    assert (
        response.headers["location"]
        == "https://couplefins.com/settle-up/2026?month=12&a=%2F"
    )


async def test_post_redirect_keeps_method_semantics() -> None:
    async with _client("https://couplefins.fly.dev") as client:
        response = await client.post("/api/v1/auth/login")
    assert response.status_code == 308


async def test_health_checks_are_never_redirected() -> None:
    async with _client("http://172.19.0.2:8000") as client:
        response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
