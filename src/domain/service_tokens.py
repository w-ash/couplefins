"""Service token rules: the secret's format, roles and their scopes, and expiry.

Format: ``cfns_`` (product ``cfn``, type ``s`` for service), 32 random base62 characters,
and a 6-character base62 CRC32 of those 32, the layout GitHub documents for its tokens.
A token with a bad checksum is refused before any database read.

Scopes name a resource and an action (``tracker:read``). A token has one role, fixed at
creation, and holds exactly that role's scopes as they are now: scopes follow the role
and are not stored per token.
"""

from datetime import UTC, date, datetime, time, timedelta
import hashlib
import re
from typing import Final
import zlib

from attrs import define

from src.domain.exceptions import ValidationError

TOKEN_PREFIX: Final = "cfns_"  # ruff: ignore[hardcoded-password-string] (a prefix)
RANDOM_LENGTH: Final = 32
CHECKSUM_LENGTH: Final = 6
BASE62: Final = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_TOKEN_SHAPE: Final = re.compile(
    rf"{TOKEN_PREFIX}[0-9A-Za-z]{{{RANDOM_LENGTH}}}[0-9A-Za-z]{{{CHECKSUM_LENGTH}}}"
)

DEFAULT_LIFETIME: Final = timedelta(days=90)
MAX_LIFETIME: Final = timedelta(days=365)
EXPIRY_CHOICES: Final = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}
DEFAULT_OVERLAP: Final = timedelta(days=7)
WARNING_WINDOW: Final = timedelta(days=14)
EXPIRES_HEADER: Final = "Couplefins-Token-Expires"

_NAME: Final = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")


def base62(value: int, width: int) -> str:
    digits: list[str] = []
    while value:
        value, rest = divmod(value, 62)
        digits.append(BASE62[rest])
    return "".join(reversed(digits)).rjust(width, "0")


def checksum(random_part: str) -> str:
    return base62(zlib.crc32(random_part.encode()), CHECKSUM_LENGTH)


def compose(random_part: str) -> str:
    """The full token for 32 random base62 characters."""
    return f"{TOKEN_PREFIX}{random_part}{checksum(random_part)}"


def well_formed(token: str) -> bool:
    """True when the token has the right shape and its checksum matches."""
    if _TOKEN_SHAPE.fullmatch(token) is None:
        return False
    body = token[len(TOKEN_PREFIX) :]
    return checksum(body[:RANDOM_LENGTH]) == body[RANDOM_LENGTH:]


def token_hash(token: str) -> str:
    """SHA-256, hex. The token is high-entropy, so no salt or slow hash is needed."""
    return hashlib.sha256(token.encode()).hexdigest()


@define(frozen=True, slots=True)
class RoleSpec:
    """A role and the fixed scopes every token of the role holds.

    ``for_person`` is True for roles that act for one person (agents).
    """

    name: str
    description: str
    scopes: tuple[str, ...]
    for_person: bool = False


# Grouped by who holds the token. The scopes of a role change only here, and every
# token of the role holds the new scopes at once.
ROLES: dict[str, RoleSpec] = {
    "sync": RoleSpec(
        name="sync",
        description=(
            "The sync job on the Mac: the read-only copy, the daily notice and its "
            "replies, the ledger read, and the plan model's push. It runs unattended: "
            "choose the long-lived expiry and keep it in the Keychain."
        ),
        scopes=(
            "tracker:read",
            "tracker:export",
            "notices:read",
            "notices:reply",
            "finance:read",
            "snapshots:write",
        ),
    ),
    "agent-read": RoleSpec(
        name="agent-read",
        description=(
            "An agent that only reads the tracker through the MCP endpoint, acting "
            "for one person."
        ),
        scopes=("tracker:read",),
        for_person=True,
    ),
    "agent-write": RoleSpec(
        name="agent-write",
        description=(
            "An agent that writes the tracker through the MCP endpoint, acting for "
            "one person; each change applies at once and its owner can undo it. "
            "Agents that share one token tell their changes apart by a "
            "self-declared label."
        ),
        scopes=("tracker:read", "tracker:write"),
        for_person=True,
    ),
    "importer": RoleSpec(
        name="importer",
        description=(
            "The private importer: rehearsals on scratch databases, then the cutover. "
            "Make it with a 7-day expiry and revoke it after the checks pass."
        ),
        scopes=("import:write", "tracker:read", "tracker:export"),
    ),
}


def role_spec(role: str) -> RoleSpec:
    spec = ROLES.get(role)
    if spec is None:
        raise ValidationError(f"Unknown role: {role!r}; roles: {', '.join(ROLES)}")
    return spec


def role_scopes(role: str) -> tuple[str, ...]:
    """The scopes a token of ``role`` holds now; none for a retired role."""
    spec = ROLES.get(role)
    return spec.scopes if spec else ()


def is_agent_role(role: str) -> bool:
    """True for a role that acts for one person through the MCP endpoint."""
    spec = ROLES.get(role)
    return spec is not None and spec.for_person


def check_name(name: str) -> str:
    if _NAME.fullmatch(name) is None:
        raise ValidationError(
            "A token name is 1-64 lowercase letters, digits, dots, dashes, or underscores"
        )
    return name


def expiry(choice: str | date | None, now: datetime) -> datetime:
    """The expiry for ``choice``: ``7d``, ``30d``, ``90d``, ``365d``, a date, or None (90 days).

    A date expires at the end of that day in ``now``'s time zone; the expiry is in UTC.
    Raise ValidationError for an unknown choice, a date not after today, or one more than
    a year away.
    """
    if choice is None:
        at = now + DEFAULT_LIFETIME
    elif isinstance(choice, date):
        at = datetime.combine(choice, time.max, tzinfo=now.tzinfo)
    elif choice in EXPIRY_CHOICES:
        at = now + timedelta(days=EXPIRY_CHOICES[choice])
    else:
        raise ValidationError(
            f"Expiry is one of {', '.join(EXPIRY_CHOICES)} or a date, got {choice!r}"
        )
    if at <= now:
        raise ValidationError("A token must expire in the future")
    if at - now > MAX_LIFETIME + timedelta(days=1):
        raise ValidationError("A token cannot expire more than one year away")
    return at.astimezone(UTC)


def is_long_lived(created_at: datetime, expires_at: datetime) -> bool:
    """A lifetime above the default: the explicit long-lived choice."""
    return expires_at - created_at > DEFAULT_LIFETIME + timedelta(days=1)


def expiring_soon(expires_at: datetime, now: datetime, created_at: datetime) -> bool:
    """Inside the warning window: 14 days, or the last half of a shorter life, so a
    7-day token (an importer's) does not warn from the day it is made."""
    window = min(WARNING_WINDOW, (expires_at - created_at) / 2)
    return now < expires_at <= now + window
