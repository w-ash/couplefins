"""The export for the read-only local copy: every current record, and history apart."""

from attrs import define

from src.application.use_cases.list_persons import list_persons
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
    async with uow:
        changes = await uow.tracker_changes.list_all()
        version = await uow.tracker_changes.newest_id()
        captures = await uow.captures.list_all()
    persons = (await list_persons(uow)).persons
    return TrackerExport(
        version=version,
        read=read,
        changes=tuple(changes),
        persons=tuple(persons),
        captures=tuple(captures),
    )


async def newest_change_id(uow: UnitOfWorkProtocol) -> str | None:
    async with uow:
        return await uow.tracker_changes.newest_id()
