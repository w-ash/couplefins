"""Full links to the app's pages, for replies read outside it (agents, chat)."""

from typing import Final

from src.config.settings import get_settings

# The review page, where a person undoes an agent's change.
REVIEW_PATH: Final = "/work/review"
# The page that lists the parties and places.
RECORDS_PATH: Final = "/work/records"


def app_url(path: str) -> str:
    """The page's full link on the canonical host; the bare path when none is set."""
    host = get_settings().canonical_host
    return f"https://{host}{path}" if host else path
