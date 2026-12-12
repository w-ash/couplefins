import asyncio
from datetime import UTC, datetime, timedelta

from httpx import AsyncClient
import jwt
import pytest

from src.application.runner import PASSWORDS, execute_use_case
from src.application.use_cases import auth
from src.config.settings import get_settings
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from tests.integration.conftest import CookieAuth, app_client, setup_couple

_PW_ALICE = "password123"
_PW_BOB = "password456"


async def test_list_auth_persons_empty(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/persons")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_auth_persons_after_setup(client: AsyncClient) -> None:
    await setup_couple(client)
    resp = await client.get("/api/v1/auth/persons")
    assert resp.status_code == 200
    names = [p["name"] for p in resp.json()]
    assert "Alice" in names
    assert "Bob" in names


async def test_login_success(client: AsyncClient) -> None:
    await setup_couple(client)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"name": "Alice", "password": _PW_ALICE},
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Alice"
    assert "couplefins_session" in resp.cookies


async def test_login_wrong_password(client: AsyncClient) -> None:
    await setup_couple(client)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"name": "Alice", "password": "wrongpassword"},
    )
    assert resp.status_code == 401


async def test_login_wrong_name(client: AsyncClient) -> None:
    await setup_couple(client)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"name": "Nobody", "password": _PW_ALICE},
    )
    assert resp.status_code == 401


async def test_me_returns_current_user(client: AsyncClient) -> None:
    await setup_couple(client)
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"name": "Alice", "password": _PW_ALICE},
    )
    auth = CookieAuth(login_resp.cookies["couplefins_session"])

    me_resp = await client.get("/api/v1/auth/me", auth=auth)
    assert me_resp.status_code == 200
    assert me_resp.json()["name"] == "Alice"


async def test_me_without_cookie(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/me")
    assert resp.status_code == 401


async def test_logout_clears_cookie(client: AsyncClient) -> None:
    await setup_couple(client)
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"name": "Alice", "password": _PW_ALICE},
    )
    auth = CookieAuth(login_resp.cookies["couplefins_session"])

    logout_resp = await client.post("/api/v1/auth/logout", auth=auth)
    assert logout_resp.status_code == 204
    assert 'couplefins_session=""' in logout_resp.headers["set-cookie"]

    me_resp = await client.get("/api/v1/auth/me")
    assert me_resp.status_code == 401


async def _login(client: AsyncClient, name: str, password: str) -> CookieAuth:
    resp = await client.post(
        "/api/v1/auth/login", json={"name": name, "password": password}
    )
    assert resp.status_code == 200, resp.text
    return CookieAuth(resp.cookies["couplefins_session"])


async def _me_status(client: AsyncClient, auth: CookieAuth) -> int:
    return (await client.get("/api/v1/auth/me", auth=auth)).status_code


async def test_change_password_ends_other_sessions_but_not_this_one(
    client: AsyncClient,
) -> None:
    await setup_couple(client)
    laptop = await _login(client, "Alice", _PW_ALICE)
    phone = await _login(client, "Alice", _PW_ALICE)

    resp = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": _PW_ALICE, "new_password": "newpass12345"},
        auth=laptop,
    )
    assert resp.status_code == 204

    # The laptop gets a new cookie; the phone's session has ended.
    assert (
        await _me_status(client, CookieAuth(resp.cookies["couplefins_session"])) == 200
    )
    assert await _me_status(client, phone) == 401
    assert await _me_status(client, laptop) == 401

    wrong = await client.post(
        "/api/v1/auth/login", json={"name": "Alice", "password": _PW_ALICE}
    )
    assert wrong.status_code == 401
    await _login(client, "Alice", "newpass12345")


async def test_change_password_wrong_current_keeps_the_session(
    client: AsyncClient,
) -> None:
    await setup_couple(client)
    auth = await _login(client, "Alice", _PW_ALICE)

    resp = await client.post(
        "/api/v1/auth/change-password",
        json={"current_password": "wrongpassword", "new_password": "newpass12345"},
        auth=auth,
    )
    # Not a 401, which the web app reads as a session that has ended.
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "INCORRECT_PASSWORD"
    assert await _me_status(client, auth) == 200


async def test_reset_partner_password_ends_the_partners_sessions(
    client: AsyncClient,
) -> None:
    await setup_couple(client)
    alice = await _login(client, "Alice", _PW_ALICE)
    bob = await _login(client, "Bob", _PW_BOB)

    resp = await client.post(
        "/api/v1/auth/reset-partner-password",
        json={"current_password": _PW_ALICE, "new_password": "bobsnewpass123"},
        auth=alice,
    )
    assert resp.status_code == 204

    assert await _me_status(client, bob) == 401
    assert await _me_status(client, alice) == 200
    await _login(client, "Bob", "bobsnewpass123")
    old = await client.post(
        "/api/v1/auth/login", json={"name": "Bob", "password": _PW_BOB}
    )
    assert old.status_code == 401


async def test_reset_partner_password_needs_the_requesters_password(
    client: AsyncClient,
) -> None:
    await setup_couple(client)
    alice = await _login(client, "Alice", _PW_ALICE)

    resp = await client.post(
        "/api/v1/auth/reset-partner-password",
        json={"current_password": "notalicespassword", "new_password": "bobsnew123"},
        auth=alice,
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "INCORRECT_PASSWORD"
    await _login(client, "Bob", _PW_BOB)


async def test_logout_everywhere_ends_every_session(client: AsyncClient) -> None:
    await setup_couple(client)
    laptop = await _login(client, "Alice", _PW_ALICE)
    phone = await _login(client, "Alice", _PW_ALICE)
    bob = await _login(client, "Bob", _PW_BOB)

    resp = await client.post("/api/v1/auth/logout-everywhere", auth=laptop)
    assert resp.status_code == 204

    assert await _me_status(client, laptop) == 401
    assert await _me_status(client, phone) == 401
    assert await _me_status(client, bob) == 200
    assert await _me_status(client, await _login(client, "Alice", _PW_ALICE)) == 200


async def test_a_token_from_before_session_numbers_stays_valid(
    client: AsyncClient,
) -> None:
    persons = await setup_couple(client)
    legacy = jwt.encode(
        {"sub": persons[0]["id"], "exp": datetime.now(UTC) + timedelta(hours=1)},
        get_settings().auth.jwt_secret,
        algorithm="HS256",
    )
    assert await _me_status(client, CookieAuth(legacy)) == 200


async def test_set_initial_password_route_is_gone(client: AsyncClient) -> None:
    await setup_couple(client)
    resp = await client.post(
        "/api/v1/auth/set-initial-password",
        json={"name": "Alice", "new_password": "newpassword123"},
    )
    assert resp.status_code in {404, 405}


async def test_responses_carry_security_headers(client: AsyncClient) -> None:
    resp = await client.get("/api/v1/auth/persons")
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert "frame-ancestors 'none'" in resp.headers["content-security-policy"]


async def test_setup_couple_requires_passwords(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/persons/setup",
        json={"name1": "Alice", "name2": "Bob"},
    )
    assert resp.status_code == 422


async def test_setup_couple_rejects_weak_password(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/persons/setup",
        json={
            "name1": "Alice",
            "name2": "Bob",
            "password1": "short",
            "password2": "password456",
        },
    )
    assert resp.status_code == 422


async def test_login_is_limited_per_name_and_address(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH__LOGIN_ATTEMPTS_PER_NAME", "2")
    async with app_client() as client:
        await setup_couple(client)
        attempts = [
            await client.post(
                "/api/v1/auth/login", json={"name": "Alice", "password": "wrongpass1"}
            )
            for _ in range(2)
        ]
        assert [r.status_code for r in attempts] == [401, 401]

        # Even the right password waits out the window.
        refused = await client.post(
            "/api/v1/auth/login", json={"name": "alice", "password": _PW_ALICE}
        )
        assert refused.status_code == 429
        assert refused.json()["error"]["code"] == "RATE_LIMIT_EXCEEDED"
        await _login(client, "Bob", _PW_BOB)

        # Alice, from her own address, still logs in.
        own = await client.post(
            "/api/v1/auth/login",
            json={"name": "Alice", "password": _PW_ALICE},
            headers={"Fly-Client-IP": "198.51.100.7"},
        )
        assert own.status_code == 200


async def test_an_overlong_name_is_refused_before_any_check(
    client: AsyncClient,
) -> None:
    resp = await client.post(
        "/api/v1/auth/login", json={"name": "A" * 51, "password": "whatever1"}
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_an_oversized_body_is_refused_unread(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/login", json={"name": "Alice", "password": "x" * 20_000}
    )
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "PAYLOAD_TOO_LARGE"
    assert resp.headers["x-content-type-options"] == "nosniff"


async def test_own_password_checks_share_the_login_limit(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AUTH__LOGIN_ATTEMPTS_PER_NAME", "3")
    async with app_client() as client:
        await setup_couple(client)
        bob = await _login(client, "Bob", _PW_BOB)
        wrong = {"current_password": "notbobs123", "new_password": "newpass12345"}
        statuses = [
            (
                await client.post("/api/v1/auth/change-password", json=wrong, auth=bob)
            ).status_code,
            (
                await client.post(
                    "/api/v1/auth/reset-partner-password", json=wrong, auth=bob
                )
            ).status_code,
            (
                await client.post("/api/v1/auth/change-password", json=wrong, auth=bob)
            ).status_code,
        ]
        # The login counted once; the two wrong guesses used the rest.
        assert statuses == [403, 403, 429]


async def _session_version(name: str) -> int:
    async def read(uow: UnitOfWorkProtocol) -> int:
        person = await uow.persons.get_by_name(name)
        assert person is not None
        return person.session_version

    return await execute_use_case(read)


async def test_concurrent_session_ends_are_never_lost(client: AsyncClient) -> None:
    await setup_couple(client)
    password = _PW_BOB
    for trial in range(3):
        bob = await _login(client, "Bob", password)
        new = f"bobtrial{trial}pass"
        before = await _session_version("Bob")
        change, everywhere = await asyncio.gather(
            client.post(
                "/api/v1/auth/change-password",
                json={"current_password": password, "new_password": new},
                auth=bob,
            ),
            client.post("/api/v1/auth/logout-everywhere", auth=bob),
        )
        password = new
        assert everywhere.status_code == 204
        # The logout may run first and end the change's session before it starts.
        assert change.status_code in {204, 401}
        expected = 2 if change.status_code == 204 else 1
        assert await _session_version("Bob") == before + expected


async def test_the_command_line_reset_ends_every_session(client: AsyncClient) -> None:
    await setup_couple(client)
    bob = await _login(client, "Bob", _PW_BOB)

    await execute_use_case(
        auth.set_password, "Bob", "resetbycli123", passwords=PASSWORDS
    )

    assert await _me_status(client, bob) == 401
    await _login(client, "Bob", "resetbycli123")
