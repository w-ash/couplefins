from collections.abc import AsyncGenerator, Callable, Generator
from contextlib import asynccontextmanager
from functools import cache
import io
import os

from attrs import define
from dotenv import load_dotenv
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient, Auth, Request, Response
import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import run_migrations
from src.interface.api.rate_limit import get_login_limiter
from tests.integration._database import (
    EMPTY_ALL,
    PUT_SEEDS,
    install_support,
    worker_database,
)

load_dotenv()

ALICE_PASSWORD = "password123"
BOB_PASSWORD = "password456"


class CookieAuth(Auth):
    """Attach a fixed session cookie via the Cookie header.

    Per-request ``auth=`` is supported (only per-request ``cookies=`` is
    deprecated in httpx 0.28 and removed in 1.0), so one AsyncClient can
    authenticate as different users request-by-request — no DeprecationWarning,
    and no mutation of the shared cookie jar.
    """

    def __init__(self, token: str, *, name: str = "couplefins_session") -> None:
        self._header = f"{name}={token}"

    def auth_flow(self, request: Request) -> Generator[Request]:
        request.headers["Cookie"] = self._header
        yield request


def _get_test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE__URL", "")
    if not url:
        pytest.skip("TEST_DATABASE__URL not set — skipping integration tests")
    if "-pooler" in url:
        msg = (
            "TEST_DATABASE__URL contains '-pooler', which looks like a production "
            "Neon endpoint. Use a non-pooled endpoint or a dedicated test branch. "
            "Integration tests empty all tables on teardown."
        )
        raise RuntimeError(msg)
    return url


async def _empty_all(engine: AsyncEngine) -> None:
    async with engine.begin() as conn:
        await conn.execute(EMPTY_ALL)


@pytest.fixture(scope="session", autouse=True)
def _setup_test_schema() -> Generator[None]:
    shared_url = _get_test_db_url()
    with worker_database(shared_url) as url:
        os.environ["TEST_DATABASE__URL"] = os.environ["DATABASE__URL"] = url
        get_settings.cache_clear()
        sync_url = get_settings().database.sync_url
        # Recreate the public schema empty before upgrading, so a database left at
        # any earlier revision, or with tables but no alembic_version row, migrates
        # from nothing.
        engine = create_engine(sync_url)
        with engine.begin() as conn:
            conn.execute(text("DROP SCHEMA IF EXISTS test_support CASCADE"))
            conn.execute(text("DROP SCHEMA public CASCADE"))
            conn.execute(text("CREATE SCHEMA public"))
        engine.dispose()
        run_migrations(sync_url)
        install_support(sync_url)
        yield
        os.environ["TEST_DATABASE__URL"] = shared_url


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession]:
    engine = create_async_engine(_get_test_db_url(), echo=False)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await _empty_all(engine)
    await engine.dispose()


@cache
def shared_app() -> FastAPI:
    """One app for every test that adds no routes: FastAPI builds its routes once."""
    from src.interface.api.app import create_app

    return create_app()


@asynccontextmanager
async def app_client(
    configure: Callable[[FastAPI], None] | None = None, *, app: FastAPI | None = None
) -> AsyncGenerator[AsyncClient]:
    """A client for ``app``, or for a fresh app, on the test database with its seeds;
    ``configure`` may add routes."""
    from src.infrastructure.persistence.database.db_connection import (
        _get_engine,
        dispose_engine,
        reset_engine_cache,
    )
    from src.interface.api.app import create_app

    url = _get_test_db_url()
    os.environ["DATABASE__URL"] = url
    get_settings.cache_clear()
    get_login_limiter.cache_clear()
    reset_engine_cache()

    app = app or create_app()
    if configure is not None:
        configure(app)
    async with _get_engine().begin() as conn:
        await conn.execute(PUT_SEEDS)

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as ac:
            yield ac
    finally:
        await _empty_all(_get_engine())
        await dispose_engine()
        get_settings.cache_clear()


@pytest.fixture
async def client() -> AsyncGenerator[AsyncClient]:
    async with app_client(app=shared_app()) as ac:
        yield ac


@define(frozen=True, slots=True)
class Couple:
    """Alice and Bob, set up and logged in; ids are the API's strings."""

    alice_id: str
    bob_id: str
    alice: CookieAuth
    bob: CookieAuth


@pytest.fixture
async def couple(client: AsyncClient) -> Couple:
    persons = await setup_couple(client)
    return Couple(
        persons[0]["id"],
        persons[1]["id"],
        await login_as(client),
        await login_as_bob(client),
    )


async def setup_couple(
    client: AsyncClient,
    password1: str = ALICE_PASSWORD,
    password2: str = BOB_PASSWORD,
) -> list[dict]:
    """Create a couple (Alice & Bob) and return the person dicts."""
    resp = await client.post(
        "/api/v1/persons/setup",
        json={
            "name1": "Alice",
            "name2": "Bob",
            "password1": password1,
            "password2": password2,
        },
    )
    return resp.json()


async def login_as(
    client: AsyncClient,
    name: str = "Alice",
    password: str = ALICE_PASSWORD,
) -> CookieAuth:
    """Log in and return a CookieAuth for authenticating subsequent requests."""
    resp = await client.post(
        "/api/v1/auth/login",
        json={"name": name, "password": password},
    )
    assert resp.status_code == 200, f"Login failed: {resp.text}"
    return CookieAuth(resp.cookies["couplefins_session"])


async def login_as_bob(client: AsyncClient) -> CookieAuth:
    """Log in as Bob and return a CookieAuth."""
    return await login_as(client, "Bob", BOB_PASSWORD)


async def setup_and_login(
    client: AsyncClient,
    password1: str = ALICE_PASSWORD,
    password2: str = BOB_PASSWORD,
) -> tuple[list[dict], CookieAuth]:
    """Create couple, log in as Alice, return (persons, auth)."""
    persons = await setup_couple(client, password1=password1, password2=password2)
    auth = await login_as(client, "Alice", password1)
    return persons, auth


async def _post_csv(
    client: AsyncClient,
    path: str,
    csv_text: str,
    auth: CookieAuth | None,
    filename: str,
    form: dict[str, str | list[str]],
) -> Response:
    return await client.post(
        path,
        data=form,
        files={"file": (filename, io.BytesIO(csv_text.encode()), "text/csv")},
        auth=auth,
    )


async def post_upload(
    client: AsyncClient,
    csv_text: str,
    auth: CookieAuth | None = None,
    *,
    filename: str = "test.csv",
    **form: str | list[str],
) -> Response:
    """POST a CSV string to the upload route as the web client does: a list sends
    one form part per value. The uploader is the session's person."""
    return await _post_csv(client, "/api/v1/uploads/", csv_text, auth, filename, form)


async def preview_csv(
    client: AsyncClient,
    csv_text: str,
    auth: CookieAuth | None = None,
    *,
    filename: str = "test.csv",
    **form: str | list[str],
) -> Response:
    """POST a CSV string to the upload preview route."""
    return await _post_csv(
        client, "/api/v1/uploads/preview", csv_text, auth, filename, form
    )


async def upload_csv(
    client: AsyncClient, csv_text: str, auth: CookieAuth | None = None
) -> dict:
    """Upload a CSV string, expect 201, and return the response JSON."""
    response = await post_upload(client, csv_text, auth)
    assert response.status_code == 201, response.text
    return response.json()
