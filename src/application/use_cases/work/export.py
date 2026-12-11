"""The export for the read-only local copy: every current record, and history apart."""

from attrs import define

from src.application.use_cases.persons import list_persons
from src.application.use_cases.work.reads import TrackerRead, read_tracker
from src.domain.entities.person import Person
from src.domain.entities.work import TrackerChange, WorkCapture
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class TrackerExport:
    version: str | None
    read: TrackerRead
    changes: tuple[TrackerChange, ...]
    persons: tuple[Person, ...]
    captures: tuple[WorkCapture, ...] = ()


async def export_tracker(uow: UnitOfWorkProtocol) -> TrackerExport:
    read = await read_tracker(uow)
    changes = await uow.tracker_changes.list_all()
    version = await uow.tracker_changes.newest_id()
    captures = await uow.captures.list_all()
    return TrackerExport(
        version=version,
        read=read,
        changes=tuple(changes),
        persons=tuple(await list_persons(uow)),
        captures=tuple(captures),
    )


async def newest_change_id(uow: UnitOfWorkProtocol) -> str | None:
    return await uow.tracker_changes.newest_id()
