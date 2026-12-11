"""Server-side store for mutation actions awaiting user confirmation.

Two-phase protocol: a write tool proposes an action (stored here with the
commit that carries it out), the client shows a confirmation card, and the
commit runs only when the person confirms. Actions expire after 5 minutes.
"""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from attrs import define

from src.domain.entities.person import Person
from src.domain.exceptions import ActionExpiredError, ForbiddenError

_TTL = timedelta(minutes=5)

type Commit = Callable[[], Awaitable[dict[str, object]]]


@define(frozen=True, slots=True)
class PendingAction:
    """A proposed write: the card's text and details, and the commit to run."""

    action_id: UUID
    person_id: UUID
    tool_name: str
    tool_input: dict[str, object]
    description: str
    details: dict[str, object]
    commit: Commit
    created_at: datetime

    async def run(self) -> dict[str, object]:
        """Run the commit. Return the confirmed result."""
        return {
            "status": "confirmed",
            "description": self.description,
            **await self.commit(),
        }


class PendingActionStore:
    """In-memory store for pending mutation confirmations.

    Thread-safe for a single-process async app (no concurrent writers).
    Actions are keyed by UUID and validated against the creating user's
    person_id on claim/cancel.
    """

    def __init__(self) -> None:
        self._actions: dict[UUID, PendingAction] = {}

    def add(self, action: PendingAction) -> None:
        self._evict_expired()
        self._actions[action.action_id] = action

    def claim(
        self, action_id: UUID, person_id: UUID, tool_name: str | None = None
    ) -> PendingAction:
        """Retrieve and remove a pending action for execution.

        Raises ActionExpiredError if not found (expired or never existed).
        Raises ForbiddenError if the action belongs to a different user, or —
        when ``tool_name`` is given — to a different tool. Both checks run
        before removal, so a rejected claim leaves the action pending.
        """
        self._evict_expired()
        action = self._actions.get(action_id)
        if action is None:
            raise ActionExpiredError("This action has expired. Please try again.")
        if action.person_id != person_id:
            raise ForbiddenError("Cannot confirm another person's action")
        if tool_name is not None and action.tool_name != tool_name:
            raise ForbiddenError(
                f"This confirmation belongs to {action.tool_name}, not "
                f"{tool_name}. The {action.tool_name} preview is still pending."
            )
        del self._actions[action_id]
        return action

    def cancel(self, action_id: UUID, person_id: UUID) -> None:
        """Remove a pending action without executing it."""
        self._evict_expired()
        action = self._actions.get(action_id)
        if action is None:
            return  # Already expired or cancelled — idempotent
        if action.person_id != person_id:
            raise ForbiddenError("Cannot cancel another person's action")
        del self._actions[action_id]

    def _evict_expired(self) -> None:
        cutoff = datetime.now(UTC) - _TTL
        expired = [aid for aid, a in self._actions.items() if a.created_at < cutoff]
        for aid in expired:
            del self._actions[aid]


pending_action_store = PendingActionStore()


def propose(
    person: Person,
    tool_input: dict[str, object],
    description: str,
    details: dict[str, object],
    commit: Commit,
    *,
    tool: str,
) -> dict[str, object]:
    """Store a proposed write. Return the pending_confirmation reply."""
    action = PendingAction(
        action_id=uuid4(),
        person_id=person.id,
        tool_name=tool,
        tool_input=dict(tool_input),
        description=description,
        details=details,
        commit=commit,
        created_at=datetime.now(UTC),
    )
    pending_action_store.add(action)
    return {
        "status": "pending_confirmation",
        "action_id": str(action.action_id),
        "description": description,
        "details": details,
    }
