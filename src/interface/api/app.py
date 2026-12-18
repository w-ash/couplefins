from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import gc
from pathlib import Path
from typing import cast

from anthropic import AsyncAnthropic
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from structlog.stdlib import get_logger

from src.application.runner import execute_use_case
from src.application.use_cases.categories import seed_category_groups
from src.application.use_cases.home.export import newest_change_id
from src.application.use_cases.settlement_merchants import seed_settlement_merchants
from src.config.constants import AppConfig
from src.config.logging import setup_logging
from src.config.settings import get_settings
from src.domain.exceptions import NotFoundError
from src.infrastructure.chat.anthropic_adapter import AnthropicAdapter
from src.infrastructure.events.home_version import home_version
from src.infrastructure.persistence.database.db_connection import (
    dispose_engine,
    init_db,
)
from src.interface.api.body_limit import BodyLimitMiddleware
from src.interface.api.canonical_host import CanonicalHostMiddleware
from src.interface.api.dependencies import is_chat_available, set_llm_client
from src.interface.api.error_handling import register_error_handlers
from src.interface.api.request_logging import RequestLoggingMiddleware
from src.interface.api.routes.auth import router as auth_router
from src.interface.api.routes.auth_apple import router as auth_apple_router
from src.interface.api.routes.budgets import router as budgets_router
from src.interface.api.routes.category_groups import router as category_groups_router
from src.interface.api.routes.chat import router as chat_router
from src.interface.api.routes.dashboard import router as dashboard_router
from src.interface.api.routes.events import router as events_router
from src.interface.api.routes.ext import router as ext_router
from src.interface.api.routes.health import router as health_router
from src.interface.api.routes.home import router as home_router
from src.interface.api.routes.home_reads import router as home_reads_router
from src.interface.api.routes.house import router as house_router
from src.interface.api.routes.insights import router as insights_router
from src.interface.api.routes.ownership import router as ownership_router
from src.interface.api.routes.persons import router as persons_router
from src.interface.api.routes.reconciliation import router as reconciliation_router
from src.interface.api.routes.settings import router as settings_router
from src.interface.api.routes.settlements import router as settlements_router
from src.interface.api.routes.tokens import router as tokens_router
from src.interface.api.routes.transactions import router as transactions_router
from src.interface.api.routes.uploads import router as uploads_router
from src.interface.api.schemas.ext import EXT_PREFIX
from src.interface.api.security_headers import (
    SecurityHeadersMiddleware,
    inline_script_hashes,
)
from src.interface.mcp.remote import MCP_PATH, RemoteMcpApp

logger = get_logger()

# This module is src/interface/api/app.py, so parents[3] is the repo root —
# the same anchoring idiom seed_category_groups uses for its fixture.
_WEB_DIST = Path(__file__).resolve().parents[3] / "web" / "dist"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
    setup_logging()
    await init_db()
    await execute_use_case(seed_category_groups)
    await execute_use_case(seed_settlement_merchants)
    home_version.set(await execute_use_case(newest_change_id))
    settings = get_settings()
    set_llm_client(
        AnthropicAdapter(AsyncAnthropic(api_key=settings.chat.anthropic_api_key))
        if settings.chat.anthropic_api_key
        else None
    )
    logger.info(
        "application_started",
        chat_available=is_chat_available(),
    )
    remote_mcp = cast(RemoteMcpApp, _app.state.remote_mcp)
    try:
        async with remote_mcp.lifespan():
            # The objects made at startup live as long as the app. Frozen, they are
            # left out of every later collection, so a full collection no longer
            # walks them all and pauses a read for about 100 ms.
            gc.collect()
            gc.freeze()
            yield
    finally:
        logger.info("application_shutting_down")
        await dispose_engine()


def _mount_static(app: FastAPI, dist: Path | None = None) -> None:
    """Serve the built single-page app from the API's own origin.

    Same-origin serving is what lets the session cookie and the frontend's
    relative /api paths work unchanged in production. A no-op when no build
    exists, which is the case during `pnpm dev` (Vite serves the app itself)
    and in CI. ``dist`` overrides the default location; it is read at call
    time so tests can point the whole app at a temporary tree.
    """
    dist = _WEB_DIST if dist is None else dist
    index_html = dist / "index.html"
    if not index_html.is_file():
        return

    assets_dir = dist / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    resolved_dist = dist.resolve()

    async def spa_catchall(path: str) -> FileResponse:
        # Never answer for the API surface. NotFoundError rather than
        # HTTPException so the response carries the {"error": {"code": ...}}
        # envelope the frontend's customFetch reads.
        if path.startswith("api/"):
            raise NotFoundError("Not found")

        # A real file wins (favicon.svg and anything else shipped in the build).
        # resolve() plus is_relative_to() rejects traversal and symlink escapes.
        candidate = dist / path
        if (
            path
            and candidate.resolve().is_relative_to(resolved_dist)
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))

        # Everything else is a client-side route; React Router owns it.
        return FileResponse(str(index_html))

    # Registered by calling the decorator rather than applying it, so the
    # handler is referenced as an argument and reads as used.
    app.get("/{path:path}", include_in_schema=False)(spa_catchall)


def create_app() -> FastAPI:
    app = FastAPI(
        title=AppConfig.TITLE,
        lifespan=lifespan,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        generate_unique_id_function=lambda route: route.name,
    )

    settings = get_settings()
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    if settings.canonical_host:
        app.add_middleware(CanonicalHostMiddleware, host=settings.canonical_host)
    app.add_middleware(RequestLoggingMiddleware)
    # The routes a stranger can call take only short JSON bodies.
    app.add_middleware(
        BodyLimitMiddleware,
        prefixes=[
            f"{AppConfig.API_V1_PREFIX}/auth",
            f"{AppConfig.API_V1_PREFIX}/persons/setup",
        ],
        max_bytes=16 * 1024,
    )
    index_html = _WEB_DIST / "index.html"
    app.add_middleware(
        SecurityHeadersMiddleware,
        script_hashes=inline_script_hashes(index_html.read_text())
        if index_html.is_file()
        else [],
        https=settings.auth.cookie_secure,
    )
    register_error_handlers(app)
    app.include_router(auth_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(auth_apple_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(health_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(persons_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(uploads_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(category_groups_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(reconciliation_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(dashboard_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(budgets_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(transactions_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(settlements_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(settings_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(insights_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(house_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(ownership_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(events_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(chat_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(tokens_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(home_router, prefix=AppConfig.API_V1_PREFIX)
    # After the home router: its fixed /home paths match before /home/{kind}.
    app.include_router(home_reads_router, prefix=AppConfig.API_V1_PREFIX)
    app.include_router(ext_router, prefix=EXT_PREFIX)

    # The agents' MCP endpoint: an ASGI app on one fixed path, before the catch-all.
    remote_mcp = RemoteMcpApp()
    app.state.remote_mcp = remote_mcp
    app.add_route(MCP_PATH, remote_mcp, methods=["GET", "POST", "DELETE"])  # pyright: ignore[reportArgumentType]

    # Last: the SPA catch-all matches every path, so any route registered after
    # it would be unreachable.
    _mount_static(app)

    return app


app = create_app()
