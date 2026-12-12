"""The household's clock: its "today" and its days, in its time zone.

The household lives in one time zone (``HOUSEHOLD__TIME_ZONE``) and the server runs in
UTC. A use case whose result depends on the day takes ``today`` or ``now``; when the
caller gives none, it reads the household's here. Stored times stay UTC.
"""

from datetime import UTC, date, datetime, time

from src.config.settings import get_settings


def household_time(at: datetime | None = None) -> datetime:
    """``at`` (now when None) in the household's time zone."""
    return (at or datetime.now(UTC)).astimezone(get_settings().household.zone)


def household_date(at: datetime | None = None) -> date:
    """The household's date at ``at`` (now when None): today, or the day a time falls on."""
    return household_time(at).date()


def day_start(day: date) -> datetime:
    """The household's midnight at the start of ``day``."""
    return datetime.combine(day, time.min, tzinfo=get_settings().household.zone)
