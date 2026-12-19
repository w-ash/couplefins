from collections.abc import Callable, Generator
from datetime import UTC, datetime, tzinfo
import os
import re

from argon2 import PasswordHasher
import pytest

from src.application.use_cases import categories
from src.application.use_cases._shared import household_clock
from src.config.settings import get_settings
from src.infrastructure.auth import password

# Tests log in many times; a test of the login limit lowers these itself.
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_NAME", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_ADDRESS", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_NAME_EVERYWHERE", "100000")
os.environ.setdefault("AUTH__LOGIN_ATTEMPTS_PER_KNOWN_DEVICE", "100000")


# Nearly every integration test makes two people and logs them in.
_SHIPPED_HASHER = password._ph
password._ph = PasswordHasher(time_cost=1, memory_cost=8, parallelism=1)

_UUID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def pytest_make_parametrize_id(val: object) -> str | None:
    """Show a UUID in a test id as "uuid": a random one differs in each xdist worker,
    and xdist refuses to run unless every worker collects the same ids."""
    if isinstance(val, str) and _UUID.search(val):
        return _UUID.sub("uuid", val)
    return None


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


@pytest.fixture
def shipped_hasher(monkeypatch: pytest.MonkeyPatch) -> None:
    """Hash passwords as the app does, at full strength and so slowly."""
    monkeypatch.setattr(password, "_ph", _SHIPPED_HASHER)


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
