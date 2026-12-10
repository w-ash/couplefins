"""Priority lists: a person's dated steps in their own words. Never edited in place:
a new list replaces the one shown, and older lists stay readable."""

from collections.abc import Sequence
from uuid import UUID, uuid4

from attrs import define

from src.application.use_cases._shared.tracker_writes import (
    PRIORITY_LISTS,
    ChangeRecorder,
    WriteContext,
)
from src.domain.entities.work import PriorityList, PriorityStep
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class StepInput:
    text: str
    item_ids: tuple[UUID, ...] = ()


@define(frozen=True, slots=True)
class CreatePriorityListCommand:
    writer_person_id: UUID
    steps: Sequence[StepInput]
    ctx: WriteContext


@define(slots=True)
class CreatePriorityListUseCase:
    async def execute(
        self, command: CreatePriorityListCommand, uow: UnitOfWorkProtocol
    ) -> PriorityList:
        """Write a new list. Raise ValidationError for a list with no steps."""
        recorder = ChangeRecorder.start(command.ctx)
        try:
            new = PriorityList(
                id=uuid4(),
                writer_person_id=command.writer_person_id,
                written_at=command.ctx.when,
                steps=tuple(
                    PriorityStep(
                        id=uuid4(),
                        position=n,
                        text=s.text.strip(),
                        item_ids=tuple(s.item_ids),
                    )
                    for n, s in enumerate(command.steps, start=1)
                ),
            )
        except ValueError as e:
            raise ValidationError(str(e)) from e
        async with uow:
            item_ids = [i for s in new.steps for i in s.item_ids]
            found = {i.id for i in await uow.work_items.get_by_ids(item_ids)}
            missing = set(item_ids) - found
            if missing:
                raise NotFoundError(f"{len(missing)} linked item(s) not found")
            saved = await uow.priority_lists.add(new)
            for step in saved.steps:
                recorder.record(
                    PRIORITY_LISTS, saved.id, f"step {step.position}", None, step.text
                )
            await recorder.save(uow)
            await uow.commit()
            return saved


async def list_priority_lists(uow: UnitOfWorkProtocol) -> list[PriorityList]:
    """Every list, newest first."""
    async with uow:
        return await uow.priority_lists.list_all()
