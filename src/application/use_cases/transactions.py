"""The couple's rows: searching them and editing their fields, tags, and
splits, each edit recorded."""

from collections.abc import Collection, Iterable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases._shared.command_validators import (
    Scope,
    as_validation_error,
    check_area_tags,
    month_range,
    require_person_for_personal_scope,
)
from src.application.use_cases._shared.entity_lookup import require_all, require_by_id
from src.application.use_cases._shared.finalization import (
    assert_months_open,
    months_of,
)
from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
    load_reconciliation_context,
)
from src.application.use_cases._shared.transaction_reads import (
    ANY_TAGS,
    TagFilter,
    fetch_listed_rows,
    fetch_scoped_rows,
)
from src.domain.advances import check_repays_labels, with_advance_split
from src.domain.entities.import_event import ImportEvent
from src.domain.entities.transaction import Transaction
from src.domain.entities.transaction_edit import TransactionEdit, edit_row
from src.domain.exceptions import ValidationError
from src.domain.filters import is_advance_row, is_joint_row
from src.domain.formatting import FieldValue
from src.domain.joint import reject_joint_rows, reject_rows_without_payer_split
from src.domain.months import month_bounds, month_of
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.split_rules import check_owner_shares, check_payer_percentage
from src.domain.validators import positive

# The value of a field that a command leaves unchanged, and its type.
UNSET = sentinel("UNSET")


@define(frozen=True, slots=True)
class BulkUpdateTransactionsCommand:
    transaction_ids: list[UUID]
    date: date | None = None
    amount: Decimal | None = None
    category: str | None = None
    notes: str | None = None
    tags: tuple[str, ...] | None = None
    payer_percentage: int | UNSET = UNSET
    household: bool | UNSET = UNSET
    is_excluded: bool | UNSET = UNSET
    # Joint rows only. None clears the value.
    depositor_person_id: UUID | UNSET | None = UNSET
    owner_shares: Mapping[UUID, int] | UNSET | None = UNSET
    edited_by_person_id: UUID | None = None


@define(frozen=True, slots=True)
class BulkUpdateTransactionsResult:
    updated_transactions: list[Transaction]
    edits: list[TransactionEdit]

    @property
    def updated_count(self) -> int:
        return len(self.updated_transactions)


def _collect_updates(
    command: BulkUpdateTransactionsCommand,
) -> dict[str, FieldValue]:
    updates: dict[str, FieldValue] = {}
    if command.date is not None:
        updates["date"] = command.date
    if command.amount is not None:
        updates["amount"] = command.amount
    if command.category is not None:
        updates["category"] = command.category
    if command.notes is not None:
        updates["notes"] = command.notes
    if command.tags is not None:
        updates["tags"] = tuple(t.lower() for t in command.tags)
        check_area_tags(updates["tags"])
    if command.payer_percentage is not UNSET:
        updates["payer_percentage"] = command.payer_percentage
    if command.household is not UNSET:
        updates["household"] = command.household
    if command.is_excluded is not UNSET:
        updates["is_excluded"] = command.is_excluded
    if command.depositor_person_id is not UNSET:
        updates["depositor_person_id"] = command.depositor_person_id
    if command.owner_shares is not UNSET:
        updates["owner_shares"] = command.owner_shares
    return updates


def _validate_command(
    command: BulkUpdateTransactionsCommand,
    updates: dict[str, FieldValue],
) -> None:
    if not command.transaction_ids:
        raise ValidationError("At least one transaction ID is required")
    if not updates:
        raise ValidationError("At least one field to update is required")
    if len(command.transaction_ids) > 1 and ("date" in updates or "amount" in updates):
        raise ValidationError(
            "date and amount can only be changed for a single transaction"
        )
    if command.payer_percentage is not UNSET:
        as_validation_error(check_payer_percentage, command.payer_percentage)


_JOINT_ONLY_FIELDS = ("depositor_person_id", "owner_shares")


def validate_bulk_changes(
    updates: Mapping[str, FieldValue],
    transactions: Iterable[Transaction],
    couple: Collection[UUID],
) -> None:
    """Reject a change a row's account does not allow.

    A joint row has no payer: its split is its owner shares, and it is
    always household. A row tagged `joint` has no payer split either and is
    household too. Only a joint row has a depositor or owner shares,
    and they name the couple. The chat assistant runs this check when it
    proposes a change, and the use case again when it applies one.
    """
    rows = list(transactions)
    if "tags" in updates:
        rows = [evolve(tx, tags=updates["tags"]) for tx in rows]
    if any(f in updates for f in _JOINT_ONLY_FIELDS) and not all(
        map(is_joint_row, rows)
    ):
        raise ValidationError(
            "Only a joint-account row has a depositor or owner shares"
        )
    if "payer_percentage" in updates:
        reject_rows_without_payer_split(rows)
    if updates.get("household") is False:
        reject_joint_rows(rows, "A joint-account row is always household")
        if any(map(is_advance_row, rows)):
            raise ValidationError("A row tagged joint is always household")
    depositor = updates.get("depositor_person_id")
    if depositor is not None and depositor not in couple:
        raise ValidationError(f"Depositor {depositor} is not one of the couple")
    shares = updates.get("owner_shares")
    if isinstance(shares, Mapping):
        as_validation_error(check_owner_shares, shares, couple)


async def _open_rows(
    uow: UnitOfWorkProtocol, transaction_ids: Iterable[UUID]
) -> dict[UUID, Transaction]:
    """The rows by id. Raise NotFoundError for a missing row and
    PeriodFinalizedError when a row's month is finalized."""
    rows = await require_all(
        uow.transactions.get_by_ids, transaction_ids, "Transaction"
    )
    await assert_months_open(uow, months_of(rows.values()))
    return rows


async def _apply_row_changes(
    uow: UnitOfWorkProtocol,
    changes: Iterable[tuple[Transaction, Mapping[str, FieldValue]]],
    *,
    editor: UUID | None,
    all_fields: bool = False,
) -> tuple[list[Transaction], list[TransactionEdit]]:
    """Set the values on each row and save the rows that change, with one
    edit for each changed field. Return the changed rows and the edits.

    `all_fields` also saves the date and the amount, which an import
    otherwise owns.
    """
    now = datetime.now(UTC)
    update = (
        uow.transactions.update_all_fields
        if all_fields
        else uow.transactions.update_mutable_fields
    )
    updated: list[Transaction] = []
    edits: list[TransactionEdit] = []
    for tx, values in changes:
        row, row_edits = edit_row(
            tx, with_advance_split(evolve(tx, **values)), at=now, editor=editor
        )
        if row_edits:
            updated.append(row)
            edits.extend(row_edits)
            await update(row)
    if edits:
        await uow.transaction_edits.save_batch(edits)
    return updated, edits


async def apply_bulk_transaction_updates(
    uow: UnitOfWorkProtocol, command: BulkUpdateTransactionsCommand
) -> BulkUpdateTransactionsResult:
    """Change the fields on the rows, without committing.

    A caller that composes several changes into one atomic change (the chat
    assistant's combined tag and field update) commits once at the end.
    """
    updates = _collect_updates(command)
    _validate_command(command, updates)

    transactions = await _open_rows(uow, command.transaction_ids)
    persons = await uow.persons.get_all()
    validate_bulk_changes(updates, transactions.values(), [p.id for p in persons])
    if isinstance(tags := updates.get("tags"), tuple):
        as_validation_error(check_repays_labels, tags, persons)

    new_date = updates.get("date")
    if (
        isinstance(new_date, date)
        and new_date != transactions[command.transaction_ids[0]].date
    ):
        await assert_months_open(uow, [month_of(new_date)])

    updated, edits = await _apply_row_changes(
        uow,
        ((transactions[tx_id], updates) for tx_id in command.transaction_ids),
        editor=command.edited_by_person_id,
        all_fields="date" in updates or "amount" in updates,
    )
    return BulkUpdateTransactionsResult(updated_transactions=updated, edits=edits)


async def bulk_update_transactions(
    uow: UnitOfWorkProtocol, command: BulkUpdateTransactionsCommand
) -> BulkUpdateTransactionsResult:
    """Change the fields on the rows, with an edit record for each change."""
    result = await apply_bulk_transaction_updates(uow, command)
    await uow.commit()
    return result


class TagAction(StrEnum):
    ADD = "add"
    REMOVE = "remove"


@define(frozen=True, slots=True)
class BulkModifyTagsCommand:
    transaction_ids: list[UUID]
    action: TagAction
    tags: list[str]
    edited_by_person_id: UUID | None = None


def changed_tags(
    existing: tuple[str, ...], action: TagAction, tags: list[str]
) -> tuple[str, ...]:
    """The tags a row has after the action. The new tags are lowercased, as
    stored tags are."""
    tags = [t.lower() for t in tags]
    match action:
        case TagAction.ADD:
            return tuple(dict.fromkeys([*existing, *tags]))
        case TagAction.REMOVE:
            return tuple(t for t in existing if t.lower() not in tags)


async def apply_bulk_tag_changes(
    uow: UnitOfWorkProtocol, command: BulkModifyTagsCommand
) -> int:
    """Add or remove tags on the rows, without committing. Return the
    number of rows changed.

    A caller that composes several changes into one atomic change (the chat
    assistant's combined tag and field update) commits once at the end.
    """
    if not command.transaction_ids:
        raise ValidationError("At least one transaction ID is required")
    if not command.tags:
        raise ValidationError("At least one tag is required")

    transactions = await _open_rows(uow, command.transaction_ids)
    persons = await uow.persons.get_all()
    changes: list[tuple[Transaction, Mapping[str, FieldValue]]] = []
    for tx_id in command.transaction_ids:
        tx = transactions[tx_id]
        new_tags = changed_tags(tx.tags, command.action, command.tags)
        check_area_tags(new_tags)
        as_validation_error(check_repays_labels, new_tags, persons)
        changes.append((tx, {"tags": new_tags}))
    updated, _ = await _apply_row_changes(
        uow, changes, editor=command.edited_by_person_id
    )
    return len(updated)


async def bulk_modify_tags(
    uow: UnitOfWorkProtocol, command: BulkModifyTagsCommand
) -> int:
    """Add or remove tags on the rows. Return the number of rows changed."""
    updated_count = await apply_bulk_tag_changes(uow, command)
    await uow.commit()
    return updated_count


@define(frozen=True, slots=True)
class SplitEntry:
    transaction_id: UUID
    payer_percentage: int


async def update_transaction_splits(
    uow: UnitOfWorkProtocol,
    splits: list[SplitEntry],
    edited_by_person_id: UUID | None = None,
) -> int:
    """Set each row's payer percentage. Return the number of rows changed."""
    if not splits:
        raise ValidationError("At least one split entry is required")

    for entry in splits:
        as_validation_error(check_payer_percentage, entry.payer_percentage)

    transactions = await _open_rows(uow, [entry.transaction_id for entry in splits])
    reject_rows_without_payer_split(transactions.values())
    _, edits = await _apply_row_changes(
        uow,
        (
            (
                transactions[entry.transaction_id],
                {"payer_percentage": entry.payer_percentage},
            )
            for entry in splits
        ),
        editor=edited_by_person_id,
    )
    await uow.commit()
    return len(edits)


@define(frozen=True, slots=True)
class GetTransactionEditsResult:
    edits: list[TransactionEdit]
    import_event: ImportEvent | None


async def get_transaction_edits(
    uow: UnitOfWorkProtocol, transaction_id: UUID
) -> GetTransactionEditsResult:
    """A row's edit history and the import that brought it in."""
    tx = await require_by_id(uow.transactions.get_by_id, transaction_id, "Transaction")
    edits = await uow.transaction_edits.get_by_transaction_id(transaction_id)
    upload = await uow.uploads.get_by_id(tx.upload_id)
    import_event = (
        ImportEvent(person_id=upload.person_id, imported_at=upload.uploaded_at)
        if upload is not None
        else None
    )
    return GetTransactionEditsResult(edits=edits, import_event=import_event)


async def get_tags(uow: UnitOfWorkProtocol) -> list[str]:
    """Every tag on the couple's rows."""
    return await uow.transactions.get_distinct_tags()


_DEFAULT_LIMIT = 20


@define(frozen=True, slots=True)
class SearchTransactionsCommand:
    """`tag_filter` keeps the rows carrying its tags and prefix."""

    year: int = field(validator=positive)
    month: int = field(validator=month_range)
    merchant: str | None = None
    category_group_id: UUID | None = None
    tag_filter: TagFilter = ANY_TAGS
    scope: Scope = "all"
    person_id: UUID | None = None
    limit: int = _DEFAULT_LIMIT

    def __attrs_post_init__(self) -> None:
        require_person_for_personal_scope(self.scope, self.person_id)


@define(frozen=True, slots=True)
class SearchTransactionsResult:
    transactions: list[Transaction]
    total_count: int


async def search_transactions(
    uow: UnitOfWorkProtocol, command: SearchTransactionsCommand
) -> SearchTransactionsResult:
    """One month's rows that match the filters, newest first, up to the limit."""
    window = month_bounds(command.year, command.month)

    ctx: ReconciliationContext | None = None
    if command.scope == "all":
        txns = await fetch_listed_rows(uow, window, tag_filter=command.tag_filter)
    else:
        # Spending scopes never list money movement; "all" keeps it
        # visible — the same rule as the Transactions page.
        ctx = await load_reconciliation_context(uow)
        txns = (
            await fetch_scoped_rows(
                uow,
                ctx,
                window,
                command.scope,
                command.person_id,
                tag_filter=command.tag_filter,
            )
        ).spending

    if command.merchant:
        needle = command.merchant.lower()
        txns = [t for t in txns if needle in t.merchant.lower()]

    if command.category_group_id:
        mappings = ctx.categories if ctx is not None else await uow.categories.get_all()
        matching_categories = {
            c.name for c in mappings if c.group_id == command.category_group_id
        }
        txns = [t for t in txns if t.category in matching_categories]

    txns.sort(key=lambda t: t.date, reverse=True)
    total = len(txns)
    return SearchTransactionsResult(
        transactions=txns[: command.limit],
        total_count=total,
    )
