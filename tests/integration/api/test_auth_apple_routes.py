from urllib.parse import parse_qs, urlparse

from httpx import AsyncClient
import pytest

from src.config.settings import get_settings
from src.domain.exceptions import AuthenticationError
from src.infrastructure.auth.apple import AppleSignIn
from tests.integration.conftest import ALICE_PASSWORD, BOB_PASSWORD, setup_couple

_ALICE_SUB = "001234.alice.0001"


@pytest.fixture
def apple(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """Configure Sign in with Apple and fake Apple's answer to the code.

    Each code maps to the Apple `sub` that Apple would return for it.
    """
    for key, value in {
        "APPLE__TEAM_ID": "TEAM123456",
        "APPLE__CLIENT_ID": "com.example.web",
        "APPLE__KEY_ID": "KEY1234567",
        "APPLE__PRIVATE_KEY": "unused-by-the-fake",
        "APPLE__REDIRECT_URI": "https://example.com/api/v1/auth/apple/callback",
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    codes: dict[str, str] = {"alice-code": _ALICE_SUB}

    async def _verify_code(_self: AppleSignIn, code: str, _nonce: str) -> str:
        if code not in codes:
            raise AuthenticationError("Apple sign-in failed")
        return codes[code]

    monkeypatch.setattr(AppleSignIn, "verify_code", _verify_code)
    return codes


async def _login(client: AsyncClient, name: str, password: str) -> None:
    resp = await client.post(
        "/api/v1/auth/login", json={"name": name, "password": password}
    )
    assert resp.status_code == 200


async def _round_trip(
    client: AsyncClient, start: str, code: str | None, password: str = ALICE_PASSWORD
) -> str:
    """Start an Apple flow (a link takes the password), come back with `code`, and
    return the redirect target."""
    if start == "link":
        started = await client.post(
            "/api/v1/auth/apple/link", json={"current_password": password}
        )
        assert started.status_code == 200, started.text
        url = started.json()["url"]
    else:
        started = await client.get(f"/api/v1/auth/apple/{start}")
        assert started.status_code == 303
        url = started.headers["location"]
    state = parse_qs(urlparse(url).query)["state"][0]
    params = {"state": state} | ({"code": code} if code else {})
    back = await client.get("/api/v1/auth/apple/callback", params=params)
    assert back.status_code == 303
    return back.headers["location"]


async def _link_alice(client: AsyncClient) -> None:
    await _login(client, "Alice", ALICE_PASSWORD)
    assert await _round_trip(client, "link", "alice-code") == "/settings?apple=linked"


async def test_providers_off_until_configured(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/providers")
    assert resp.json() == {"apple": False}
    assert (await client.get("/api/v1/auth/apple/login")).status_code == 404


async def test_providers_on_when_configured(
    apple: dict[str, str], client: AsyncClient
) -> None:
    resp = await client.get("/api/v1/auth/providers")
    assert resp.json() == {"apple": True}


async def test_start_redirects_to_apple(
    apple: dict[str, str], client: AsyncClient
) -> None:
    resp = await client.get("/api/v1/auth/apple/login")
    assert resp.status_code == 303
    assert resp.headers["location"].startswith(
        "https://appleid.apple.com/auth/authorize?"
    )
    assert "couplefins_apple_flow" in resp.cookies


async def test_link_needs_a_session(apple: dict[str, str], client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/apple/link", json={"current_password": ALICE_PASSWORD}
    )
    assert resp.status_code == 401


async def test_link_needs_the_password_not_only_a_session(
    apple: dict[str, str], client: AsyncClient
) -> None:
    await setup_couple(client)
    await _login(client, "Alice", ALICE_PASSWORD)
    resp = await client.post(
        "/api/v1/auth/apple/link", json={"current_password": "notalices1"}
    )
    assert resp.status_code == 403
    assert "couplefins_apple_flow" not in resp.cookies


async def test_link_then_log_in_with_apple(
    apple: dict[str, str], client: AsyncClient
) -> None:
    await setup_couple(client)
    await _link_alice(client)
    me = await client.get("/api/v1/auth/me")
    assert me.json()["apple_linked"] is True

    client.cookies.clear()
    assert await _round_trip(client, "login", "alice-code") == "/"
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json()["name"] == "Alice"


async def test_unlinked_apple_id_cannot_log_in(
    apple: dict[str, str], client: AsyncClient
) -> None:
    await setup_couple(client)
    assert await _round_trip(client, "login", "alice-code") == "/?apple=not_linked"
    assert (await client.get("/api/v1/auth/me")).status_code == 401


async def test_partner_cannot_link_the_same_apple_id(
    apple: dict[str, str], client: AsyncClient
) -> None:
    await setup_couple(client)
    await _link_alice(client)

    client.cookies.clear()
    await _login(client, "Bob", BOB_PASSWORD)
    assert (
        await _round_trip(client, "link", "alice-code", BOB_PASSWORD)
        == "/settings?apple=taken"
    )
    me = await client.get("/api/v1/auth/me")
    assert me.json()["apple_linked"] is False


async def test_cancel_at_apple_says_cancelled(
    apple: dict[str, str], client: AsyncClient
) -> None:
    assert await _round_trip(client, "login", None) == "/?apple=cancelled"


async def test_rejected_code_fails(apple: dict[str, str], client: AsyncClient) -> None:
    await setup_couple(client)
    await _login(client, "Alice", ALICE_PASSWORD)
    assert await _round_trip(client, "link", "bogus") == "/settings?apple=failed"


async def test_state_mismatch_fails(apple: dict[str, str], client: AsyncClient) -> None:
    await client.get("/api/v1/auth/apple/login")
    resp = await client.get(
        "/api/v1/auth/apple/callback",
        params={"code": "alice-code", "state": "forged"},
    )
    assert resp.headers["location"] == "/?apple=failed"
    assert "couplefins_session" not in resp.cookies


async def test_callback_without_flow_cookie_fails(
    apple: dict[str, str], client: AsyncClient
) -> None:
    resp = await client.get(
        "/api/v1/auth/apple/callback",
        params={"code": "alice-code", "state": "anything"},
    )
    assert resp.headers["location"] == "/?apple=failed"


async def test_unlink(apple: dict[str, str], client: AsyncClient) -> None:
    await setup_couple(client)
    await _link_alice(client)

    resp = await client.delete("/api/v1/auth/apple")
    assert resp.status_code == 200
    assert resp.json()["apple_linked"] is False

    client.cookies.clear()
    assert await _round_trip(client, "login", "alice-code") == "/?apple=not_linked"
