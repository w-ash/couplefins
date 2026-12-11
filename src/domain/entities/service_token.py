"""A named bearer token for a job or an agent that calls the app.

Only a SHA-256 of the secret and its last four characters are kept. A token has one role,
fixed at creation, and holds that role's scopes as they were when it was made or last
rotated. It
expires on a date chosen at creation, stops working the moment it is revoked, and, once
rotated, works until its overlap ends.
"""

from datetime import datetime
from typing import Literal
from uuid import UUID

from attrs import define, evolve

from src.domain.service_tokens import expiring_soon as in_warning_window

type TokenState = Literal["live", "overlap", "expired", "revoked", "superseded"]


@define(frozen=True, slots=True)
class ServiceToken:
    """One token. ``created_by_person_id`` is None when the CLI made it.

    ``overlap_ends_at`` is set on a token that was rotated: it works until then. The
    successor names it in ``rotated_from_id``.
    """

    id: UUID
    name: str
    role: str
    scopes: tuple[str, ...]
    for_person_id: UUID | None
    token_hash: str
    last_four: str
    note: str
    created_at: datetime
    created_by_person_id: UUID | None
    expires_at: datetime
    last_used_at: datetime | None
    last_used_route: str | None
    rotated_from_id: UUID | None
    overlap_ends_at: datetime | None
    revoked_at: datetime | None
    revoked_by_person_id: UUID | None
    failed_uses: int
    last_failed_at: datetime | None
    last_failed_reason: str | None

    def __attrs_post_init__(self) -> None:
        if not self.name.strip():
            raise ValueError("name must not be empty")
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be after created_at")
        if len(self.last_four) != 4:  # ruff: ignore[magic-value-comparison]
            raise ValueError("last_four must be four characters")

    def state(self, now: datetime) -> TokenState:
        """Where the token stands at ``now``. Only ``live`` and ``overlap`` authenticate."""
        if self.revoked_at is not None:
            return "revoked"
        if self.overlap_ends_at is not None and now >= self.overlap_ends_at:
            return "superseded"
        if now >= self.expires_at:
            return "expired"
        if self.overlap_ends_at is not None:
            return "overlap"
        return "live"

    def expiring_soon(self, now: datetime) -> bool:
        """Live and inside the warning window."""
        return self.state(now) == "live" and in_warning_window(
            self.expires_at, now, self.created_at
        )

    def works(self, now: datetime) -> bool:
        return self.state(now) in {"live", "overlap"}

    def used(self, now: datetime, route: str) -> ServiceToken:
        return evolve(self, last_used_at=now, last_used_route=route)

    def failed(self, now: datetime, reason: str) -> ServiceToken:
        return evolve(
            self,
            failed_uses=self.failed_uses + 1,
            last_failed_at=now,
            last_failed_reason=reason,
        )
