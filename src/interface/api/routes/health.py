from urllib.parse import urlparse

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import text

from src.config.constants import AppConfig
from src.config.settings import get_settings
from src.infrastructure.persistence.database.db_connection import get_session
from src.interface.api.dependencies import is_chat_available

router = APIRouter(tags=["health"])


class LivenessResponse(BaseModel):
    status: str


# Process liveness only — deliberately no DB round trip. The Fly health check
# probes this every 30s; a query here would reset Neon's autosuspend timer
# forever, and a transient DB outage would restart a machine whose startup path
# (init_db -> alembic upgrade) needs that same database.
# include_in_schema=False keeps it out of the OpenAPI spec and the generated
# client — this endpoint is for the platform, not the app.
@router.get("/health/live", include_in_schema=False)
async def liveness() -> LivenessResponse:
    return LivenessResponse(status="ok")


class HealthResponse(BaseModel):
    status: str
    version: str
    schema_version: str
    schema_current: str
    schema_ok: bool
    database_host: str
    database_mode: str
    chat_available: bool
    # The Work page shows in the navigation only when the tracker is open.
    tracker_open: bool


@router.get("/health")
async def health_check() -> HealthResponse:
    settings = get_settings()
    parsed = urlparse(settings.database.url)
    host = parsed.hostname or "unknown"

    if "neon" in host:
        mode = (
            "Neon (pooled)" if settings.database.is_pooled_endpoint else "Neon (direct)"
        )
    else:
        mode = "Local PostgreSQL"

    async with get_session() as session:
        row = await session.execute(text("SELECT version_num FROM alembic_version"))
        schema_current = row.scalar_one_or_none() or "unknown"

    return HealthResponse(
        status="ok",
        version=AppConfig.APP_VERSION,
        schema_version=AppConfig.SCHEMA_VERSION,
        schema_current=schema_current,
        schema_ok=schema_current == AppConfig.SCHEMA_VERSION,
        database_host=host,
        database_mode=mode,
        chat_available=is_chat_available(),
        tracker_open=settings.tracker.open,
    )
