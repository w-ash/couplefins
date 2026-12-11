from uuid import UUID

from attrs import define, field

from src.application.use_cases._shared.command_validators import (
    month_range,
)
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.transaction_reads import fetch_settlement_rows
from src.domain.constants import CoupleDefaults
from src.domain.entities.person import Person
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.export.adjustments import Adjustment, compute_adjustments
from src.domain.export.csv_renderer import render_adjustment_csv
from src.domain.months import month_bounds
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import positive


@define(frozen=True, slots=True)
class ExportAdjustmentsCommand:
    person_id: UUID
    year: int = field(validator=positive)
    month: int = field(validator=month_range)


@define(frozen=True, slots=True)
class ExportAdjustmentsResult:
    csv_content: str
    filename: str
    person_name: str
    adjustment_count: int


@define(frozen=True, slots=True)
class PreviewAdjustmentsResult:
    adjustments: list[Adjustment]
    person_name: str
    adjustment_count: int


async def _load_adjustments(
    uow: UnitOfWorkProtocol, command: ExportAdjustmentsCommand
) -> tuple[Person, list[Adjustment]]:
    """Validate person, load transactions, compute adjustments."""
    ctx = await load_reconciliation_context(uow)
    persons = ctx.persons
    if len(persons) != CoupleDefaults.EXPECTED_PERSON_COUNT:
        raise ValidationError(
            f"Expected {CoupleDefaults.EXPECTED_PERSON_COUNT} persons, found {len(persons)}"
        )

    target = next((p for p in persons if p.id == command.person_id), None)
    if target is None:
        raise NotFoundError(f"Person {command.person_id} not found")

    if not target.adjustment_account.strip():
        raise ValidationError(f"Adjustment account not configured for {target.name}")

    # Adjustments cover every settlement-relevant row (pct < 100), household
    # or not — spotted and personal-split expenses adjust Monarch too.
    transactions = await fetch_settlement_rows(
        uow, ctx, month_bounds(command.year, command.month)
    )
    adjustments = compute_adjustments(transactions, target)
    return target, adjustments


async def export_adjustments(
    uow: UnitOfWorkProtocol, command: ExportAdjustmentsCommand
) -> ExportAdjustmentsResult:
    """A partner's adjustment rows for one month, as a CSV to import into Monarch."""
    target, adjustments = await _load_adjustments(uow, command)
    csv_content = render_adjustment_csv(adjustments)
    filename = (
        f"adjustments-{target.name.lower()}-{command.year}-{command.month:02d}.csv"
    )

    return ExportAdjustmentsResult(
        csv_content=csv_content,
        filename=filename,
        person_name=target.name,
        adjustment_count=len(adjustments),
    )


async def preview_adjustments(
    uow: UnitOfWorkProtocol, command: ExportAdjustmentsCommand
) -> PreviewAdjustmentsResult:
    """A partner's adjustment rows for one month, to show before the export."""
    target, adjustments = await _load_adjustments(uow, command)

    return PreviewAdjustmentsResult(
        adjustments=adjustments,
        person_name=target.name,
        adjustment_count=len(adjustments),
    )
