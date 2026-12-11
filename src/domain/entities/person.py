from typing import Literal, get_args
from uuid import UUID

from attrs import define

ThemePreference = Literal["system", "light", "dark"]
THEME_PREFERENCES: tuple[ThemePreference, ...] = get_args(ThemePreference)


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
