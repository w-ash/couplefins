"""Checks of a signed-in person's own password, before a change to their
account or to what can act for the household."""

from fastapi import Request

from src.application.runner import PASSWORDS, execute_use_case
from src.application.use_cases import auth
from src.domain.entities.person import Person
from src.interface.api.known_device import device_of
from src.interface.api.rate_limit import client_address, get_login_limiter


def count_password_check(request: Request, person: Person) -> None:
    """Count a check of ``person``'s password against the login limit (429 past it)."""
    get_login_limiter().check(
        person.name, client_address(request), device_of(request, person)
    )


async def confirm_own_password(request: Request, person: Person, password: str) -> None:
    """Count the check, then refuse a wrong password (403 INCORRECT_PASSWORD)."""
    count_password_check(request, person)
    await execute_use_case(
        auth.confirm_password, person.id, password, passwords=PASSWORDS
    )
