from collections.abc import Mapping
from datetime import datetime
from typing import cast
from uuid import UUID, uuid4

from attrs import define, evolve

from src.domain.entities.transaction import Transaction
from src.domain.formatting import FieldValue, field_str


@define(frozen=True, slots=True)
class TransactionEdit:
    id: UUID
    transaction_id: UUID
    field_name: str
    old_value: str
    new_value: str
    edited_at: datetime
    edited_by_person_id: UUID | None = None


def edit_row(
    tx: Transaction,
    values: Mapping[str, FieldValue],
    *,
    at: datetime,
    editor: UUID | None,
) -> tuple[Transaction, list[TransactionEdit]]:
    """Return the row with `values` set, and one edit for each field that changes.

    The first change of the date or the amount keeps the old value in
    `original_date` or `original_amount`.
    """
    edits = [
        TransactionEdit(
            id=uuid4(),
            transaction_id=tx.id,
            field_name=name,
            old_value=field_str(old),
            new_value=field_str(new),
            edited_at=at,
            edited_by_person_id=editor,
        )
        for name, new in values.items()
        if (old := cast(FieldValue, getattr(tx, name))) != new
    ]
    originals: dict[str, FieldValue] = {}
    if values.get("date", tx.date) != tx.date and tx.original_date is None:
        originals["original_date"] = tx.date
    if values.get("amount", tx.amount) != tx.amount and tx.original_amount is None:
        originals["original_amount"] = tx.amount
    return evolve(tx, **values, **originals), edits
