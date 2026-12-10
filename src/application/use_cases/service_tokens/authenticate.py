"""Resolve a bearer token to the principal it stands for, on every request.

Nothing is cached beyond the request, so a revoked token is refused on the very next
one. A use moves ``last_used_at``; a refused use of a known token (expired, revoked, or
rotated away) is counted against it, so the Settings list shows the failed uses.
"""

from datetime import datetime
from uuid import UUID

from attrs import define

from src.application.use_cases.service_tokens.manage import Clock, utc_now
from src.domain.exceptions import AuthenticationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.service_tokens import expiring_soon, token_hash, well_formed


@define(frozen=True, slots=True)
class ServicePrincipal:
    """Who a request with a service token acts as."""

    token_id: UUID
    name: str
    role: str
    scopes: tuple[str, ...]
    for_person_id: UUID | None
    expires_at: datetime
    expiring_soon: bool


@define(frozen=True, slots=True)
class AuthenticateTokenCommand:
    secret: str
    route: str


@define(slots=True)
class AuthenticateTokenUseCase:
    clock: Clock = utc_now

    async def execute(
        self, command: AuthenticateTokenCommand, uow: UnitOfWorkProtocol
    ) -> ServicePrincipal:
        """Return the principal, or raise AuthenticationError naming why not.

        A malformed token or a bad checksum is refused before any database read.
        """
        if not well_formed(command.secret):
            raise AuthenticationError("Malformed token")
        now = self.clock()
        async with uow:
            token = await uow.service_tokens.get_by_hash(token_hash(command.secret))
            if token is None:
                raise AuthenticationError("Unknown token")
            state = token.state(now)
            if not token.works(now):
                await uow.service_tokens.save(token.failed(now, state))
                await uow.commit()
                raise AuthenticationError(f"Token {state}")
            await uow.service_tokens.save(token.used(now, command.route))
            await uow.commit()
            return ServicePrincipal(
                token_id=token.id,
                name=token.name,
                role=token.role,
                scopes=token.scopes,
                for_person_id=token.for_person_id,
                expires_at=token.expires_at,
                expiring_soon=state == "live"
                and expiring_soon(token.expires_at, now, token.created_at),
            )
