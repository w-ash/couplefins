"""The export for the read-only local copy: every current record, and history apart."""

from attrs import define

from src.application.use_cases.home.reads import HomeRead, read_home
from src.application.use_cases.persons import list_persons
from src.domain.entities.home import Capture, Change
from src.domain.entities.person import Person
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class HomeExport:
    version: str | None
    read: HomeRead
    changes: tuple[Change, ...]
    persons: tuple[Person, ...]
    captures: tuple[Capture, ...] = ()


async def export_home(uow: UnitOfWorkProtocol) -> HomeExport:
    read = await read_home(uow)
    version = await uow.changes.newest_id()
    captures = await uow.captures.list_all()
    return HomeExport(
        version=version,
        read=read,
        changes=tuple(await uow.changes.list_all()),
        persons=tuple(await list_persons(uow)),
        captures=tuple(captures),
    )


async def newest_change_id(uow: UnitOfWorkProtocol) -> str | None:
    return await uow.changes.newest_id()
