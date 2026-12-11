"""Finalizing a month locks its transactions and budgets; unfinalizing
opens it again."""

from datetime import UTC, datetime
import uuid

import attrs
from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    month_range,
)
from src.domain.entities.reconciliation_period import ReconciliationPeriod
from src.domain.exceptions import ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import positive


@define(frozen=True, slots=True)
class FinalizePeriodCommand:
    year: int = field(validator=positive)
    month: int = field(validator=month_range)
    notes: str = ""


@define(frozen=True, slots=True)
class UnfinalizePeriodCommand:
    year: int = field(validator=positive)
    month: int = field(validator=month_range)


async def finalize_period(
    uow: UnitOfWorkProtocol, command: FinalizePeriodCommand
) -> ReconciliationPeriod:
    """Finalize a month, with the couple's notes. Raise ValidationError when
    it is finalized already."""
    existing = await uow.reconciliation_periods.get_by_period(
        command.year, command.month
    )
    if existing and existing.is_finalized:
        raise ValidationError(
            f"Period {command.year}-{command.month:02d} is already finalized"
        )

    now = datetime.now(UTC)
    if existing:
        period = attrs.evolve(
            existing, is_finalized=True, finalized_at=now, notes=command.notes
        )
    else:
        period = ReconciliationPeriod(
            id=uuid.uuid4(),
            year=command.year,
            month=command.month,
            is_finalized=True,
            finalized_at=now,
            notes=command.notes,
            created_at=now,
        )
    saved = await uow.reconciliation_periods.save(period)
    await uow.commit()
    return saved


async def unfinalize_period(
    uow: UnitOfWorkProtocol, command: UnfinalizePeriodCommand
) -> ReconciliationPeriod:
    """Open a finalized month again. Raise ValidationError when it is not
    finalized."""
    existing = await uow.reconciliation_periods.get_by_period(
        command.year, command.month
    )
    if not existing or not existing.is_finalized:
        raise ValidationError(
            f"Period {command.year}-{command.month:02d} is not finalized"
        )

    # Notes record what the couple agreed at close — clearing them
    # isn't necessary to unlock the period (is_finalized/finalized_at
    # already mark that) and would destroy that record.
    saved = await uow.reconciliation_periods.save(
        attrs.evolve(existing, is_finalized=False, finalized_at=None)
    )
    await uow.commit()
    return saved
