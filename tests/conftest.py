from collections.abc import Callable, Generator
from datetime import UTC, datetime, tzinfo
import os

import pytest

from src.application.use_cases import categories
from src.application.use_cases._shared import household_clock
from src.config.settings import get_settings

# The work tracker is open in tests, as in development; production keeps it closed
# until the cutover. A test of the closed tracker sets it off itself.
os.environ.setdefault("TRACKER__OPEN", "true")
# Tests log in many times; a test of the login limit lowers these itself.
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_NAME", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_ADDRESS", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_KNOWN_DEVICE", "100000")


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        path = str(item.fspath)
        if "/tests/unit/" in path:
            item.add_marker(pytest.mark.unit)
        elif "/tests/integration/" in path:
            item.add_marker(pytest.mark.integration)


@pytest.fixture(autouse=True)
def seed_from_the_committed_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    """Seed the taxonomy every environment has, never a laptop's own.

    `data/category_groups.json` is gitignored and present only on the
    couple's machines, where it takes precedence. Left alone, the suite would
    assert against one taxonomy locally and another in CI.
    """
    monkeypatch.setattr(
        categories,
        "LOCAL_FIXTURE_PATH",
        categories.LOCAL_FIXTURE_PATH.with_name("absent.json"),
    )


# An example household zone, and 20:00 there on Aug 31: already Sep 1 in UTC.
EXAMPLE_ZONE = "America/Chicago"
EVENING = datetime(2026, 9, 1, 1, 0, tzinfo=UTC)


@pytest.fixture
def household_zone(
    monkeypatch: pytest.MonkeyPatch,
) -> Generator[Callable[[str], None]]:
    """Set ``HOUSEHOLD__TIME_ZONE`` for the rest of the test."""

    def _set(name: str) -> None:
        monkeypatch.setenv("HOUSEHOLD__TIME_ZONE", name)
        get_settings.cache_clear()

    yield _set
    get_settings.cache_clear()


@pytest.fixture
def household_evening(
    household_zone: Callable[[str], None], monkeypatch: pytest.MonkeyPatch
) -> datetime:
    """The household in ``EXAMPLE_ZONE`` with its clock at ``EVENING``."""

    class _Clock(datetime):
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            return EVENING.astimezone(tz)

    household_zone(EXAMPLE_ZONE)
    monkeypatch.setattr(household_clock, "datetime", _Clock)
    return EVENING
