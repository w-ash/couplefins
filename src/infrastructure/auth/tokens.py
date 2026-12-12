from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from uuid import UUID

from attrs import define
import jwt


@define(frozen=True, slots=True)
class AccessToken:
    """What a valid session token says: whose it is, and their session number."""

    person_id: UUID
    session_version: int


def _encode(payload: Mapping[str, object], key: str) -> str:
    return jwt.encode(dict(payload), key, algorithm="HS256")  # pyright: ignore[reportUnknownMemberType]


def _decode(token: str, key: str) -> dict[str, object]:
    return jwt.decode(token, key, algorithms=["HS256"])  # pyright: ignore[reportUnknownMemberType]


def create_access_token(token: AccessToken, secret: str, expires_minutes: int) -> str:
    payload = {
        "sub": str(token.person_id),
        "sv": token.session_version,
        "exp": datetime.now(UTC) + timedelta(minutes=expires_minutes),
    }
    return _encode(payload, secret)


_DECODE_ERRORS = (jwt.InvalidTokenError, KeyError, ValueError, TypeError)


def decode_access_token(token: str, secret: str) -> AccessToken | None:
    """Read a session token. A token without "sv" carries session number 0."""
    try:
        payload = _decode(token, secret)
        version = payload.get("sv", 0)
        if type(version) is not int:
            return None
        return AccessToken(person_id=UUID(str(payload["sub"])), session_version=version)
    except _DECODE_ERRORS:
        return None


@define(frozen=True, slots=True)
class KnownDevice:
    """What a valid known-device token says: the person who logged in on this
    device, their session number then, and the device's own id."""

    person_id: UUID
    session_version: int
    device_id: str


def _device_key(secret: str) -> str:
    # A key of its own, so a session token is never read as a device token, or the
    # reverse.
    return f"{secret}:known-device"


def create_device_token(device: KnownDevice, secret: str, expires_days: int) -> str:
    payload = {
        "sub": str(device.person_id),
        "sv": device.session_version,
        "did": device.device_id,
        "exp": datetime.now(UTC) + timedelta(days=expires_days),
    }
    return _encode(payload, _device_key(secret))


def decode_device_token(token: str, secret: str) -> KnownDevice | None:
    try:
        payload = _decode(token, _device_key(secret))
        version = payload["sv"]
        device_id = payload["did"]
        if type(version) is not int or not isinstance(device_id, str) or not device_id:
            return None
        return KnownDevice(
            person_id=UUID(str(payload["sub"])),
            session_version=version,
            device_id=device_id,
        )
    except _DECODE_ERRORS:
        return None
