"""Helpers for service-token tests: a test role, creating tokens, bearer auth."""

from collections.abc import Generator
from datetime import UTC, datetime, timedelta

from fastapi import FastAPI
from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, _IncludedRouter
from httpx import AsyncClient, Auth, Request
import pytest

from src.application.runner import execute_use_case
from src.application.use_cases.service_tokens import (
    CreateTokenCommand,
    create_token as create_token_record,
)
from src.domain.service_tokens import ROLES, RoleSpec
from src.infrastructure.auth.service_token_secrets import new_service_token
from tests.integration.conftest import ALICE_PASSWORD, CookieAuth

TEST_ROLE = RoleSpec(name="test", description="Tests only", scopes=("demo:read",))
TEST_WRITE_ROLE = RoleSpec(
    name="test-write", description="Tests only", scopes=("demo:read", "demo:write")
)


@pytest.fixture
def test_role(monkeypatch: pytest.MonkeyPatch) -> RoleSpec:
    monkeypatch.setitem(ROLES, TEST_ROLE.name, TEST_ROLE)
    monkeypatch.setitem(ROLES, TEST_WRITE_ROLE.name, TEST_WRITE_ROLE)
    return TEST_ROLE


class Bearer(Auth):
    def __init__(self, secret: str) -> None:
        self._header = f"Bearer {secret}"

    def auth_flow(self, request: Request) -> Generator[Request]:
        request.headers["Authorization"] = self._header
        yield request


async def create_token(
    client: AsyncClient,
    auth: CookieAuth,
    name: str = "job",
    role: str = "test",
    **body: object,
) -> tuple[dict, Bearer]:
    response = await client.post(
        "/api/v1/tokens",
        json={"current_password": ALICE_PASSWORD, "name": name, "role": role, **body},
        auth=auth,
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    return payload["token"], Bearer(payload["secret"])


async def create_token_at(
    created: datetime,
    name: str = "job",
    role: str = "test",
    expires: str = "90d",
    for_person_id: str | None = None,
) -> Bearer:
    """A token as if created at ``created``, for expiry tests."""
    command = CreateTokenCommand(
        name=name,
        role=role,
        expires=expires,
        note="",
        for_person_id=for_person_id,
        actor_id=None,
    )
    issued = await execute_use_case(
        create_token_record, command, new_secret=new_service_token, now=created
    )
    return Bearer(issued.secret)


def days_ago(days: int) -> datetime:
    return datetime.now(UTC) - timedelta(days=days)


def effective_routes(app: FastAPI) -> list[tuple[str, set[str], Dependant]]:
    """Every API route as (full path, methods, dependant), routers included."""
    found: list[tuple[str, set[str], Dependant]] = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            found.append((route.path, set(route.methods), route.dependant))
        elif isinstance(route, _IncludedRouter):
            found.extend(
                (c.path, set(c.methods or ()), c.dependant)
                for c in route.effective_route_contexts()
            )
    return found


# Creating or rotating a token takes the signed-in person's password; the
# helpers above sign in as Alice.
OWN_PASSWORD = {"current_password": ALICE_PASSWORD}
