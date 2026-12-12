from functools import cache
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field, PositiveInt, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class LoggingConfig(BaseModel):
    output: Literal["json", "console"] = "console"
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    # Opt-in rotating file sink. Unset means console only, which is what a
    # container wants: the platform captures stdout and a file on an ephemeral
    # disk is write-only. `None` rather than a default-on flag because an empty
    # env value would parse to Path("."), which is truthy and wrong.
    file_path: Path | None = None


# Query parameters libpq accepts but asyncpg does not. `sslmode` is translated
# into the `ssl` connect arg below; `channel_binding` is simply dropped, since
# asyncpg negotiates SCRAM channel binding itself. psycopg understands both, so
# `sync_url` keeps them for Alembic.
_LIBPQ_ONLY_PARAMS = frozenset({"sslmode", "channel_binding"})


class DatabaseConfig(BaseModel):
    url: str = "postgresql+asyncpg://localhost:5432/couplefins"
    echo: bool = False

    @property
    def sync_url(self) -> str:
        return self.url.replace("+asyncpg", "+psycopg")

    @property
    def is_pooled_endpoint(self) -> bool:
        return "-pooler" in self.url

    @property
    def async_url(self) -> str:
        """URL with libpq-only parameters removed.

        asyncpg passes unknown query parameters straight to ``connect()`` as
        keyword arguments and raises TypeError on the ones only libpq
        understands. Neon's connection strings carry both of them.
        """
        parsed = urlparse(self.url)
        params = parse_qs(parsed.query)
        if not _LIBPQ_ONLY_PARAMS & params.keys():
            return self.url
        for name in _LIBPQ_ONLY_PARAMS:
            params.pop(name, None)
        return urlunparse(parsed._replace(query=urlencode(params, doseq=True)))

    @property
    def async_connect_args(self) -> dict[str, object]:
        """Connect args for asyncpg, including ssl translated from sslmode."""
        args: dict[str, object] = {}
        if "sslmode=" in self.url:
            args["ssl"] = "require"
        return args


# HS256 signing keys must be >=32 bytes (RFC 7518 §3.2 / PyJWT InsecureKeyLength).
_MIN_JWT_SECRET_BYTES = 32
# Public in this repository, so it signs development sessions only.
_DEV_JWT_SECRET = "couplefins-dev-secret-change-in-prod"  # ruff: ignore[hardcoded-password-string]


class AuthConfig(BaseModel):
    jwt_secret: str = _DEV_JWT_SECRET
    token_expiry_minutes: int = 60 * 24 * 7  # 7 days
    cookie_name: str = "couplefins_session"
    cookie_secure: bool = False  # True in prod (HTTPS)
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    # Password checks allowed in each window. A device without a known-device
    # cookie for the name meets the first three; a known device meets only its
    # own budget. The test suite raises them.
    login_attempts_per_name: PositiveInt = 10  # per name, from one client address
    login_attempts_per_address: PositiveInt = 30
    login_attempts_per_name_everywhere: PositiveInt = 50  # per name, all addresses
    login_attempts_per_known_device: PositiveInt = 20
    login_window_seconds: PositiveInt = 15 * 60
    # How long a device stays known after its last login.
    known_device_days: Annotated[int, Field(gt=0, le=3650)] = 90
    known_device_cookie_name: str = "couplefins_device"

    @field_validator("jwt_secret")
    @classmethod
    def _min_secret_bytes(cls, v: str) -> str:
        # Reject a short secret at startup instead of leaking a runtime
        # InsecureKeyLengthWarning on every token sign. Count bytes, not code
        # points.
        if len(v.encode("utf-8")) < _MIN_JWT_SECRET_BYTES:
            raise ValueError(
                f"jwt_secret must be at least {_MIN_JWT_SECRET_BYTES} bytes for HS256"
            )
        return v

    @model_validator(mode="after")
    def _check_secret_and_cookies(self) -> AuthConfig:
        # A secure cookie means a real deployment, where the public development
        # secret would let anyone sign a session.
        if self.cookie_secure and self.jwt_secret == _DEV_JWT_SECRET:
            raise ValueError("Set AUTH__JWT_SECRET: the development secret is public")
        if self.known_device_cookie_name == self.cookie_name:
            raise ValueError("The known-device and session cookies need two names")
        return self


class AppleConfig(BaseModel):
    """Sign in with Apple credentials. Sign in with Apple is off until all are set."""

    team_id: str = ""
    client_id: str = ""  # the Services ID
    key_id: str = ""
    private_key: str = ""  # the .p8 file's PEM text
    redirect_uri: str = ""

    @property
    def configured(self) -> bool:
        return all((
            self.team_id,
            self.client_id,
            self.key_id,
            self.private_key,
            self.redirect_uri,
        ))


# Mirrors the Anthropic SDK's OutputConfigParam.effort literal — a typo'd
# CHAT__EFFORT env value fails at startup instead of 400ing every chat request.
type EffortLevel = Literal["low", "medium", "high", "xhigh", "max"]


class ChatConfig(BaseModel):
    anthropic_api_key: str | None = None
    model_id: str = "claude-opus-4-8"
    max_turns: int = 24
    max_tokens: int = 16384
    effort: EffortLevel = "high"
    enable_code_execution: bool = True
    subagent_max_turns: int = 12
    subagent_effort: EffortLevel = "low"


class TrackerConfig(BaseModel):
    # Off in production until the cutover run turns it on; on in development,
    # tests, and rehearsal databases. While off, only the import writes.
    open: bool = False


class HouseholdConfig(BaseModel):
    # The household's IANA time zone: its "today", the notice's day, and the month a
    # payment falls in. Stored times stay UTC.
    time_zone: str = "UTC"

    @field_validator("time_zone")
    @classmethod
    def _known_zone(cls, v: str) -> str:
        ZoneInfo(v)  # raises for a name the zone database does not hold
        return v

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.time_zone)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    logging: LoggingConfig = LoggingConfig()
    database: DatabaseConfig = DatabaseConfig()
    auth: AuthConfig = AuthConfig()
    apple: AppleConfig = AppleConfig()
    chat: ChatConfig = ChatConfig()
    tracker: TrackerConfig = TrackerConfig()
    household: HouseholdConfig = HouseholdConfig()
    cors_origins: list[str] = ["http://localhost:5174"]
    # Hostname every request is redirected to. Unset serves any host.
    canonical_host: str | None = None


@cache
def get_settings() -> Settings:
    return Settings()
