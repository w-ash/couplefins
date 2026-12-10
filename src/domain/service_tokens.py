"""Service token rules: the secret's format, roles and their scopes, and expiry.

Format: ``cfns_`` (product ``cfn``, type ``s`` for service), 32 random base62 characters,
and a 6-character base62 CRC32 of those 32, the layout GitHub documents for its tokens.
A token with a bad checksum is refused before any database read.

Scopes name a resource and an action (``tracker:read``). A token has one role, and its
scopes come from that role's allowed list. Each role arrives with the version that first
needs it, by adding a ``RoleSpec`` to ``ROLES``; an agent role is ``agent:<name>``.
"""

from datetime import date, datetime, time, timedelta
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
# A lifetime above the default is the explicit long-lived choice, named on the list.
LONG_LIVED_ABOVE: Final = DEFAULT_LIFETIME
EXPIRY_CHOICES: Final = {"7d": 7, "30d": 30, "90d": 90, "365d": 365}
DEFAULT_OVERLAP: Final = timedelta(days=7)
WARNING_WINDOW: Final = timedelta(days=14)
EXPIRES_HEADER: Final = "Couplefins-Token-Expires"

_NAME: Final = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}")
_SCOPE: Final = re.compile(r"[a-z]+:[a-z]+")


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
    """A role's allowed scopes, the ones preselected on create, and its rules.

    ``for_person`` is True for roles that act for one person (agents).
    """

    name: str
    description: str
    allowed: tuple[str, ...]
    preselected: tuple[str, ...]
    for_person: bool = False
    # True for roles named per token, as ``agent:<name>``.
    named: bool = False


# Each version adds the role it needs here (docs/backlog/v1.17.x.md).
ROLES: dict[str, RoleSpec] = {
    "importer": RoleSpec(
        name="importer",
        description=(
            "The private importer: rehearsals on scratch databases, then the cutover. "
            "Make it with a 7-day expiry and revoke it after the checks pass."
        ),
        allowed=("import:write", "tracker:read"),
        preselected=("import:write", "tracker:read"),
    ),
    "sync": RoleSpec(
        name="sync",
        description=(
            "The sync job that keeps the read-only copy on the Mac. It runs unattended: "
            "choose the long-lived expiry and keep it in the Keychain."
        ),
        allowed=("tracker:read", "notices:read", "notices:reply"),
        preselected=("tracker:read", "notices:read", "notices:reply"),
    ),
    "money-push": RoleSpec(
        name="money-push",
        description=(
            "The outside plan model's push of area and cost-line figures. It runs "
            "unattended: choose the long-lived expiry and keep it in the Keychain."
        ),
        allowed=("snapshots:write",),
        preselected=("snapshots:write",),
    ),
    "agent": RoleSpec(
        name="agent",
        description=(
            "One agent role acting for one person, named agent:<name>. Read-only "
            "unless an owner adds tracker:write; its held changes go to that person."
        ),
        allowed=("tracker:read", "tracker:write"),
        preselected=("tracker:read",),
        for_person=True,
        named=True,
    ),
    "reader": RoleSpec(
        name="reader",
        description=(
            "A tool that reads the finance record through the Read API: the morning "
            "check's ledger read and the outside account log each hold one."
        ),
        allowed=("finance:read",),
        preselected=("finance:read",),
    ),
}

AGENT_PREFIX: Final = "agent:"


def role_family(role: str) -> str:
    """``agent:<name>`` roles share the ``agent`` spec."""
    return "agent" if role.startswith(AGENT_PREFIX) else role


def role_spec(role: str) -> RoleSpec:
    spec = ROLES.get(role_family(role))
    if spec is None:
        raise ValidationError(f"Unknown role: {role!r}")
    if spec.named and (
        not role.startswith(AGENT_PREFIX)
        or _NAME.fullmatch(role.removeprefix(AGENT_PREFIX)) is None
    ):
        raise ValidationError(
            "An agent role is agent:<name>, lowercase letters and digits"
        )
    return spec


def check_name(name: str) -> str:
    if _NAME.fullmatch(name) is None:
        raise ValidationError(
            "A token name is 1-64 lowercase letters, digits, dots, dashes, or underscores"
        )
    return name


def check_scopes(role: str, scopes: tuple[str, ...] | None) -> tuple[str, ...]:
    """The scopes for a new token: the role's preselected set when none are given.

    Raise ValidationError for a scope outside the role's allowed list or an empty set.
    """
    spec = role_spec(role)
    chosen = spec.preselected if scopes is None else tuple(sorted(set(scopes)))
    if not chosen:
        raise ValidationError("A token needs at least one scope")
    bad = [s for s in chosen if _SCOPE.fullmatch(s) is None or s not in spec.allowed]
    if bad:
        raise ValidationError(
            f"Scopes not allowed for role {role}: {', '.join(bad)}; "
            f"allowed: {', '.join(spec.allowed)}"
        )
    return chosen


def expiry(choice: str | date | None, now: datetime) -> datetime:
    """The expiry for ``choice``: ``7d``, ``30d``, ``90d``, ``365d``, a date, or None (90 days).

    A date expires at the end of that day (UTC). Raise ValidationError for an unknown
    choice, a date not after today, or one more than a year away.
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
    return at


def is_long_lived(created_at: datetime, expires_at: datetime) -> bool:
    return expires_at - created_at > LONG_LIVED_ABOVE + timedelta(days=1)


def expiring_soon(
    expires_at: datetime, now: datetime, created_at: datetime | None = None
) -> bool:
    """Inside the warning window: 14 days, or the last half of a shorter life, so a
    7-day token (an importer's) does not warn from the day it is made."""
    window = WARNING_WINDOW
    if created_at is not None:
        window = min(window, (expires_at - created_at) / 2)
    return now < expires_at <= now + window
