"""Full links to the app's pages, for replies read outside it (agents, chat)."""

from typing import Final
from uuid import UUID

from src.config.settings import get_settings

# The review page, where a person undoes an agent's change.
REVIEW_PATH: Final = "/home/review"


def party_path(party_id: UUID) -> str:
    """The party's page."""
    return f"/home/people/{party_id}"


def place_path(place_id: UUID) -> str:
    """The place's page."""
    return f"/home/places/{place_id}"


def app_url(path: str) -> str:
    """The page's full link on the canonical host; the bare path when none is set."""
    host = get_settings().canonical_host
    return f"https://{host}{path}" if host else path
