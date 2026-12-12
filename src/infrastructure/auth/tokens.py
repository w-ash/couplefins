from datetime import UTC, datetime, timedelta
from uuid import UUID

from attrs import define
import jwt


@define(frozen=True, slots=True)
class AccessToken:
    """What a valid session token says: whose it is, and their session number."""

    person_id: UUID
    session_version: int


def create_access_token(token: AccessToken, secret: str, expires_minutes: int) -> str:
    payload = {
        "sub": str(token.person_id),
        "sv": token.session_version,
        "exp": datetime.now(UTC) + timedelta(minutes=expires_minutes),
    }
    return jwt.encode(payload, secret, algorithm="HS256")  # pyright: ignore[reportUnknownMemberType]


_DECODE_ERRORS = (jwt.InvalidTokenError, KeyError, ValueError, TypeError)


def decode_access_token(token: str, secret: str) -> AccessToken | None:
    """Read a session token. A token without "sv" carries session number 0."""
    try:
        payload: dict[str, object] = jwt.decode(token, secret, algorithms=["HS256"])  # pyright: ignore[reportUnknownMemberType]
        version = payload.get("sv", 0)
        if not isinstance(version, int) or isinstance(version, bool):
            return None
        return AccessToken(person_id=UUID(str(payload["sub"])), session_version=version)
    except _DECODE_ERRORS:
        return None
