from datetime import UTC, date, datetime
from decimal import Decimal
import uuid

import attrs

from src.domain.entities.transaction_edit import edit_row
from tests.fixtures.factories import make_transaction

NOW = datetime(2026, 3, 1, tzinfo=UTC)


def test_records_one_edit_per_changed_field() -> None:
    tx = make_transaction(category="Dining Out", payer_percentage=100)
    editor = uuid.uuid4()

    row, edits = edit_row(
        tx,
        attrs.evolve(tx, category="Fast Food", payer_percentage=50),
        at=NOW,
        editor=editor,
    )

    assert (row.category, row.payer_percentage) == ("Fast Food", 50)
    assert [(e.field_name, e.old_value, e.new_value) for e in edits] == [
        ("category", "Dining Out", "Fast Food"),
        ("payer_percentage", "100", "50"),
    ]
    assert all(e.transaction_id == tx.id for e in edits)
    assert all(e.edited_at == NOW and e.edited_by_person_id == editor for e in edits)


def test_unchanged_values_give_no_edit() -> None:
    tx = make_transaction(category="Dining Out")

    row, edits = edit_row(
        tx, attrs.evolve(tx, category="Dining Out"), at=NOW, editor=None
    )

    assert row == tx
    assert edits == []


def test_first_date_and_amount_change_keeps_the_originals() -> None:
    tx = make_transaction(date=date(2026, 1, 5), amount=Decimal("-10.00"))

    row, edits = edit_row(
        tx,
        attrs.evolve(tx, date=date(2026, 1, 6), amount=Decimal("-12.00")),
        at=NOW,
        editor=None,
    )

    assert (row.original_date, row.original_amount) == (tx.date, tx.amount)
    assert [e.field_name for e in edits] == ["date", "amount"]

    again, _ = edit_row(
        row, attrs.evolve(row, date=date(2026, 1, 7)), at=NOW, editor=None
    )
    assert again.original_date == tx.date
