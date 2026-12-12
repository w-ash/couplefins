"""v1.17.1: service tokens, scope checks, lifecycle, and the Settings routes."""

from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI
from httpx import AsyncClient
import pytest
from sqlalchemy import text
from structlog.testing import capture_logs

from src.application.use_cases.service_tokens import ServicePrincipal
from src.config.settings import get_settings
from src.domain.service_tokens import ROLES, RoleSpec, compose
from src.infrastructure.persistence.database.db_connection import get_session
from src.interface.api.app import create_app
from src.interface.api.dependencies import (
    declared_scopes,
    refuse_undeclared_scope,
    require_scope,
)
from src.interface.api.rate_limit import get_login_limiter
from tests.integration.api._tokens import (
    OWN_PASSWORD,
    Bearer,
    create_token,
    create_token_at,
    days_ago,
    effective_routes,
    test_role,  # ruff: ignore[unused-import] (fixture)
)
from tests.integration.conftest import (
    app_client,
    login_as_bob,
    setup_and_login,
)

SELF = "/api/ext/v1/token"
DEMO = "/api/ext/v1/_demo"


def _add_demo_routes(app: FastAPI) -> None:
    async def demo(
        principal: Annotated[ServicePrincipal, Depends(require_scope("demo:write"))],
    ) -> dict[str, str]:
        return {"name": principal.name}

    async def undeclared() -> dict[str, str]:
        return {"ok": "no"}

    guard = [Depends(refuse_undeclared_scope)]
    app.add_api_route(DEMO, demo, methods=["GET"], dependencies=guard)
    app.add_api_route(DEMO + "/open", undeclared, methods=["GET"], dependencies=guard)
    # Ahead of the built frontend's catch-all, which matches every path.
    routes = app.router.routes
    routes[:0] = [routes.pop(), routes.pop()]


@pytest.fixture
async def ext_client(test_role: RoleSpec) -> AsyncClient:  # ruff: ignore[redefined-while-unused]
    async with app_client(_add_demo_routes) as ac:
        yield ac  # type: ignore[misc]


async def _count_rows_with(secret: str) -> int:
    async with get_session() as session:
        rows = await session.execute(
            text(
                "SELECT count(*) FROM service_tokens WHERE "
                "token_hash = :s OR note = :s OR name = :s OR last_four = :s"
            ),
            {"s": secret},
        )
        return int(rows.scalar_one())


class TestScopeChecks:
    async def test_created_token_reads_its_own_record(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, bearer = await create_token(ext_client, auth, note="Keychain: job")
        response = await ext_client.get(SELF, auth=bearer)
        assert response.status_code == 200
        body = response.json()
        assert body == {
            "name": "job",
            "role": "test",
            "scopes": ["demo:read"],
            "expires_at": body["expires_at"],
        }
        assert record["last_used_at"] is None
        listed = (await ext_client.get("/api/v1/tokens", auth=auth)).json()
        assert listed[0]["last_used_at"] is not None
        assert listed[0]["last_used_route"] == SELF

    async def test_unknown_and_malformed_tokens_get_401(
        self, ext_client: AsyncClient
    ) -> None:
        unknown = Bearer(compose("B" * 32))
        assert (await ext_client.get(SELF, auth=unknown)).status_code == 401
        assert (
            await ext_client.get(SELF, auth=Bearer("cfns_nonsense"))
        ).status_code == 401
        assert (await ext_client.get(SELF)).status_code == 401

    @pytest.mark.parametrize("header", ["Basic abc", "Bearer", "Bearer   ", "cfns_x"])
    async def test_malformed_header_gets_401_and_is_logged(
        self, ext_client: AsyncClient, header: str
    ) -> None:
        with capture_logs() as logs:
            response = await ext_client.get(SELF, headers={"Authorization": header})
        assert response.status_code == 401
        refused = [e for e in logs if e["event"] == "service_token_refused"]
        assert [e["route"] for e in refused] == [SELF]

    async def test_bad_checksum_is_refused_before_any_query(
        self, ext_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from src.application.use_cases import service_tokens

        def no_db(*_: object, **__: object) -> None:
            raise AssertionError("database read for a bad checksum")

        good = compose("C" * 32)
        broken = good[:-1] + ("x" if good[-1] != "x" else "y")
        monkeypatch.setattr(service_tokens, "token_hash", no_db)
        response = await ext_client.get(SELF, auth=Bearer(broken))
        assert response.status_code == 401

    async def test_missing_scope_gets_403(self, ext_client: AsyncClient) -> None:
        _, auth = await setup_and_login(ext_client)
        _, reader = await create_token(ext_client, auth, name="reader")
        _, writer = await create_token(
            ext_client, auth, name="writer", role="test-write"
        )
        assert (await ext_client.get(DEMO, auth=reader)).status_code == 403
        assert (await ext_client.get(DEMO, auth=writer)).status_code == 200

    async def test_route_without_scope_refuses_every_token(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        _, writer = await create_token(ext_client, auth, role="test-write")
        assert (await ext_client.get(DEMO + "/open", auth=writer)).status_code == 403

    async def test_token_never_authenticates_api_v1(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        _, bearer = await create_token(ext_client, auth)
        ext_client.cookies.clear()
        for path in ("/api/v1/tokens", "/api/v1/persons/", "/api/v1/settings/accounts"):
            assert (await ext_client.get(path, auth=bearer)).status_code == 401, path

    async def test_session_cookie_never_authenticates_ext(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        assert (await ext_client.get(SELF, auth=auth)).status_code == 401

    async def test_no_row_holds_the_secret(self, ext_client: AsyncClient) -> None:
        _, auth = await setup_and_login(ext_client)
        _, bearer = await create_token(ext_client, auth)
        secret = bearer._header.removeprefix("Bearer ")
        assert await _count_rows_with(secret) == 0


def test_every_ext_route_declares_a_scope() -> None:
    ext = [r for r in effective_routes(create_app()) if r[0].startswith("/api/ext/")]
    assert ext, "no /api/ext routes found"
    assert [path for path, _, dep in ext if not declared_scopes(dep)] == []


class TestLifecycle:
    async def test_expired_token_gets_401_and_shows_failed_use(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        bearer = await create_token_at(days_ago(100))
        assert (await ext_client.get(SELF, auth=bearer)).status_code == 401
        [listed] = (await ext_client.get("/api/v1/tokens", auth=auth)).json()
        assert listed["state"] == "expired"
        assert listed["failed_uses"] == 1
        assert listed["last_failed_reason"] == "expired"

    async def test_rotation_overlaps_then_only_successor(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, old = await create_token(ext_client, auth)
        rotated = await ext_client.post(
            f"/api/v1/tokens/{record['id']}/rotate", json=OWN_PASSWORD, auth=auth
        )
        assert rotated.status_code == 201
        new = Bearer(rotated.json()["secret"])
        assert rotated.json()["token"]["name"] == "job"
        assert rotated.json()["token"]["rotated_from_id"] == record["id"]
        assert (await ext_client.get(SELF, auth=old)).status_code == 200
        assert (await ext_client.get(SELF, auth=new)).status_code == 200
        ended = await ext_client.post(
            f"/api/v1/tokens/{record['id']}/end-overlap", auth=auth
        )
        assert ended.json()["state"] == "superseded"
        assert (await ext_client.get(SELF, auth=old)).status_code == 401
        assert (await ext_client.get(SELF, auth=new)).status_code == 200

    async def test_a_live_token_holds_its_roles_current_scopes(
        self, ext_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        _, bearer = await create_token(ext_client, auth)
        assert (await ext_client.get(DEMO, auth=bearer)).status_code == 403
        widened = RoleSpec("test", "t", ("demo:read", "demo:write"))
        monkeypatch.setitem(ROLES, "test", widened)
        assert (await ext_client.get(DEMO, auth=bearer)).status_code == 200
        assert (await ext_client.get(SELF, auth=bearer)).json()["scopes"] == [
            "demo:read",
            "demo:write",
        ]
        listed = (await ext_client.get("/api/v1/tokens", auth=auth)).json()
        assert listed[0]["scopes"] == ["demo:read", "demo:write"]

    async def test_token_of_a_retired_role_cannot_rotate(
        self, ext_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, _ = await create_token(ext_client, auth)
        monkeypatch.delitem(ROLES, "test")
        rotated = await ext_client.post(
            f"/api/v1/tokens/{record['id']}/rotate", json=OWN_PASSWORD, auth=auth
        )
        assert rotated.status_code == 422
        assert "Unknown role" in rotated.text

    async def test_revoked_token_refused_on_next_request(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, bearer = await create_token(ext_client, auth)
        assert (await ext_client.get(SELF, auth=bearer)).status_code == 200
        await ext_client.post(f"/api/v1/tokens/{record['id']}/revoke", auth=auth)
        assert (await ext_client.get(SELF, auth=bearer)).status_code == 401

    async def test_expiring_token_warns_both_owners_and_sets_header(
        self, ext_client: AsyncClient
    ) -> None:
        _, alice = await setup_and_login(ext_client)
        bob = await login_as_bob(ext_client)
        soon = await create_token_at(days_ago(80))
        far = await create_token_at(days_ago(1), name="far")
        response = await ext_client.get(SELF, auth=soon)
        expires = response.json()["expires_at"][:10]
        assert response.headers["Couplefins-Token-Expires"] == expires
        assert (
            "Couplefins-Token-Expires"
            not in (await ext_client.get(SELF, auth=far)).headers
        )
        for owner in (alice, bob):
            warnings = (
                await ext_client.get("/api/v1/tokens/warnings", auth=owner)
            ).json()
            assert [w["name"] for w in warnings] == ["job"]

    async def test_default_expiry_is_90_days_and_cap_is_a_year(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, _ = await create_token(ext_client, auth)
        created = datetime.fromisoformat(record["created_at"])
        expires = datetime.fromisoformat(record["expires_at"])
        assert expires - created == timedelta(days=90)
        assert record["long_lived"] is False
        far = (datetime.now(UTC) + timedelta(days=400)).date().isoformat()
        response = await ext_client.post(
            "/api/v1/tokens",
            json={**OWN_PASSWORD, "name": "far", "role": "test", "expires": far},
            auth=auth,
        )
        assert response.status_code == 422
        long, _ = await create_token(ext_client, auth, name="long", expires="365d")
        assert long["long_lived"] is True


class TestManagement:
    @pytest.mark.parametrize("action", ["create", "rotate"])
    async def test_making_a_token_takes_the_password_and_meets_the_limit(
        self, ext_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, action: str
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, _ = await create_token(ext_client, auth)
        monkeypatch.setenv("AUTH__LOGIN_ATTEMPTS_PER_NAME", "2")
        get_settings.cache_clear()
        get_login_limiter.cache_clear()
        path, body = (
            ("/api/v1/tokens", {"name": "other", "role": "test"})
            if action == "create"
            else (f"/api/v1/tokens/{record['id']}/rotate", {})
        )
        statuses = [
            (
                await ext_client.post(
                    path, json={**body, "current_password": "notalices1"}, auth=auth
                )
            ).status_code
            for _ in range(3)
        ]
        assert statuses == [403, 403, 429]
        listed = (await ext_client.get("/api/v1/tokens", auth=auth)).json()
        assert [t["name"] for t in listed] == ["job"]

    async def test_each_owner_sees_and_revokes_the_others_token(
        self, ext_client: AsyncClient
    ) -> None:
        persons, alice = await setup_and_login(ext_client)
        bob = await login_as_bob(ext_client)
        record, _ = await create_token(ext_client, alice)
        listed = (await ext_client.get("/api/v1/tokens", auth=bob)).json()
        assert [t["created_by_person_id"] for t in listed] == [persons[0]["id"]]
        revoked = await ext_client.post(
            f"/api/v1/tokens/{record['id']}/revoke", auth=bob
        )
        assert revoked.json()["revoked_by_person_id"] == persons[1]["id"]

    async def test_duplicate_current_name_is_refused(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        await create_token(ext_client, auth)
        response = await ext_client.post(
            "/api/v1/tokens",
            json={**OWN_PASSWORD, "name": "job", "role": "test"},
            auth=auth,
        )
        assert response.status_code == 409

    async def test_roles_and_tokens_need_a_session(
        self, ext_client: AsyncClient
    ) -> None:
        assert (await ext_client.get("/api/v1/tokens/roles")).status_code == 401
        _, auth = await setup_and_login(ext_client)
        roles = (await ext_client.get("/api/v1/tokens/roles", auth=auth)).json()
        by_name = {r["name"]: r for r in roles}
        assert by_name["test"]["scopes"] == ["demo:read"]
        assert {
            n: (r["scopes"], r["for_person"])
            for n, r in by_name.items()
            if not n.startswith("test")
        } == {
            "sync": (
                [
                    "tracker:read",
                    "tracker:export",
                    "notices:read",
                    "notices:reply",
                    "finance:read",
                    "snapshots:write",
                ],
                False,
            ),
            "agent-read": (["tracker:read"], True),
            "agent-write": (["tracker:read", "tracker:write"], True),
            "importer": (["import:write", "tracker:read", "tracker:export"], False),
        }

    @pytest.mark.parametrize("role", ["reader", "money-push", "agent", "agent:checker"])
    async def test_retired_roles_are_refused_at_creation(
        self, ext_client: AsyncClient, role: str
    ) -> None:
        persons, auth = await setup_and_login(ext_client)
        response = await ext_client.post(
            "/api/v1/tokens",
            json={
                **OWN_PASSWORD,
                "name": "old",
                "role": role,
                "for_person_id": persons[0]["id"],
            },
            auth=auth,
        )
        assert response.status_code == 422
        assert "Unknown role" in response.text

    async def test_scopes_cannot_be_chosen_at_creation(
        self, ext_client: AsyncClient
    ) -> None:
        _, auth = await setup_and_login(ext_client)
        record, _ = await create_token(
            ext_client, auth, scopes=["demo:read", "demo:write"]
        )
        assert record["scopes"] == ["demo:read"]


async def test_cli_lists_and_revokes_without_the_app(
    test_role: RoleSpec,  # ruff: ignore[redefined-while-unused]
    db_session: object,  # truncates the tables afterwards
) -> None:
    import os
    import subprocess  # ruff: ignore[suspicious-subprocess-import]
    import sys

    from src.application.runner import execute_use_case
    from src.application.use_cases.service_tokens import list_tokens
    from tests.integration.conftest import _get_test_db_url

    env = {**os.environ, "DATABASE__URL": _get_test_db_url()}
    # The CLI process has no test role, so create through the use case, then
    # list and revoke through the CLI as recovery would.
    await create_token_at(days_ago(1), name="cli-job")

    def cli(*args: str) -> str:
        done = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [sys.executable, "-m", "src.cli", "tokens", *args],
            env=env,
            capture_output=True,
            text=True,
            check=True,
        )
        return done.stdout

    assert "cli-job\ttest\tlive" in cli("list")
    assert "Revoked cli-job" in cli("revoke", "cli-job")
    [token] = await execute_use_case(list_tokens)
    assert token.revoked_at is not None
    assert token.revoked_by_person_id is None
