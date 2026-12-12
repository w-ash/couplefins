"""The tracker's version: the id of the newest change, held in memory.

Loaded once (at boot, or on the first check), and read again from the change log after
each commit that wrote a tracker change, so it names the newest change, as the export
does: a settled, undone, or reversed change saved again does not move it back. A version
check runs no database query, and a copy that is current never wakes the database. One machine serves the app, so one process holds the truth.
"""

from typing import Final


class TrackerVersion:
    def __init__(self) -> None:
        self._value: str | None = None
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def value(self) -> str | None:
        return self._value

    def set(self, value: str | None) -> None:
        self._value = value
        self._loaded = True


tracker_version: Final = TrackerVersion()
