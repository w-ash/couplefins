"""The couple's people, looked up by the names a model or client sends."""

from collections.abc import Iterable
from uuid import UUID

from src.domain.entities.person import Person
from src.domain.exceptions import ToolExecutionError


def person_named(persons: Iterable[Person], name: str) -> Person:
    """The person with this name, in any case. Raise ToolExecutionError when
    there is none, and name the couple."""
    people = list(persons)
    wanted = name.strip().lower()
    match = next((p for p in people if p.name.lower() == wanted), None)
    if match is None:
        couple = ", ".join(p.name for p in people) or "(none configured)"
        raise ToolExecutionError(f"Unknown person: {name}. The couple is: {couple}")
    return match


def name_of(persons: Iterable[Person], person_id: UUID | None) -> str | None:
    """The name of the person with this id, or None."""
    return next((p.name for p in persons if p.id == person_id), None)
