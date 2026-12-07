from uuid import UUID

from attrs import define


@define(frozen=True, slots=True)
class Person:
    id: UUID
    name: str
    adjustment_account: str = ""
    password_hash: str = ""
    theme_preference: str = "system"
    chat_voice: str = "fiona"
    # The `sub` claim of the linked Apple ID. Unset means no Apple ID is linked.
    apple_sub: str | None = None
