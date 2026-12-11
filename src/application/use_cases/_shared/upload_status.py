from collections import Counter
from datetime import date
import uuid

from attrs import define

from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
)
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True)
class UploadStatus:
    person_id: uuid.UUID
    person_name: str
    has_uploaded: bool
    upload_count: int


async def load_upload_statuses(
    uow: UnitOfWorkProtocol, ctx: ReconciliationContext, window: tuple[date, date]
) -> list[UploadStatus]:
    """For each partner, the number of their uploads with a row in the window."""
    uploads = await uow.uploads.get_by_person_ids_with_transactions_in_date_range(
        ctx.person_ids, *window
    )
    counts = Counter(u.person_id for u in uploads)
    return [
        UploadStatus(
            person_id=p.id,
            person_name=p.name,
            has_uploaded=counts[p.id] > 0,
            upload_count=counts[p.id],
        )
        for p in ctx.persons
    ]
