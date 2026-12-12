from typing import Literal, get_args
from uuid import UUID

from attrs import define

# The named alias keeps its name in the API schema; the plain one gives the
# values at runtime.
_ThemeValues = Literal["system", "light", "dark"]
type ThemePreference = _ThemeValues
THEME_PREFERENCES: tuple[ThemePreference, ...] = get_args(_ThemeValues)


@define(frozen=True, slots=True)
class Person:
    id: UUID
    name: str
    adjustment_account: str = ""
    password_hash: str = ""
    theme_preference: ThemePreference = "system"
    chat_voice: str = "fiona"
    # The `sub` claim of the linked Apple ID. Unset means no Apple ID is linked.
    apple_sub: str | None = None
    # A session token is valid only while it carries this number. Raising it
    # ends every session the person has.
    session_version: int = 0
