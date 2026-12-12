"""The known-device cookie: proof that a person logged in on this device before.

It is issued at each successful login, for the person who logged in, and lets
that person's later password checks skip the limits strangers meet. It is
signed with its own key derived from the JWT secret, bound to the person's
session number (so ending their sessions forgets every device), HttpOnly,
Secure over HTTPS, SameSite=Lax, sent only to /api/v1/auth, and lasts
``known_device_days`` from the last login.
"""

import secrets

from fastapi import Request, Response

from src.application.runner import execute_use_case
from src.application.use_cases import auth
from src.config.constants import AppConfig
from src.config.settings import get_settings
from src.domain.entities.person import Person
from src.infrastructure.auth.tokens import (
    KnownDevice,
    create_device_token,
    decode_device_token,
)

_PATH = f"{AppConfig.API_V1_PREFIX}/auth"


def _claim(request: Request) -> KnownDevice | None:
    config = get_settings().auth
    token = request.cookies.get(config.known_device_cookie_name)
    return decode_device_token(token, config.jwt_secret) if token else None


def device_of(request: Request, person: Person) -> str | None:
    """The device's id when its cookie is valid for ``person``, else None."""
    claim = _claim(request)
    if (
        claim is None
        or claim.person_id != person.id
        or claim.session_version != person.session_version
    ):
        return None
    return claim.device_id


async def device_for_name(request: Request, name: str) -> str | None:
    """The device's id when its cookie is valid for the person named ``name``."""
    claim = _claim(request)
    if claim is None or not await execute_use_case(
        auth.holds_session_number, name, claim.person_id, claim.session_version
    ):
        return None
    return claim.device_id


def remember_device(response: Response, person: Person, device_id: str | None) -> None:
    """Mark this device known for ``person``, keeping its id when it has one."""
    config = get_settings().auth
    token = create_device_token(
        KnownDevice(
            person_id=person.id,
            session_version=person.session_version,
            device_id=device_id or secrets.token_urlsafe(16),
        ),
        config.jwt_secret,
        config.known_device_days,
    )
    response.set_cookie(
        key=config.known_device_cookie_name,
        value=token,
        httponly=True,
        secure=config.cookie_secure,
        samesite="lax",
        max_age=config.known_device_days * 24 * 60 * 60,
        path=_PATH,
    )


def forget_device(response: Response) -> None:
    response.delete_cookie(key=get_settings().auth.known_device_cookie_name, path=_PATH)
