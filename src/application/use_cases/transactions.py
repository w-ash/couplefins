"""The couple's rows: searching them and editing their fields, tags, and
splits, each edit recorded."""

import asyncio
from collections.abc import Collection, Iterable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import Enum, StrEnum
from uuid import UUID

from attrs import define, evolve, field

from src.application.use_cases._shared.command_validators import (
    Scope,
    as_validation_error,
    check_area_tags,
    month_range,
    positive_int,
    require_person_for_personal_scope,
)
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.finalization import assert_months_open
from src.application.use_cases._shared.reconciliation_context import (
    ReconciliationContext,
    load_reconciliation_context,
)
from src.application.use_cases._shared.transaction_pipeline import (
    NO_PAYER_SPLIT,
    compute_edit,
    fetch_and_validate,
    reject_joint_rows,
)
from src.application.use_cases._shared.transaction_reads import (
    ANY_TAGS,
    TagFilter,
    fetch_listed_rows,
    fetch_scoped_rows,
)
from src.domain.entities.import_event import ImportEvent
from src.domain.entities.transaction import Transaction
from src.domain.entities.transaction_edit import TransactionEdit
from src.domain.exceptions import ValidationError
from src.domain.filters import is_joint_row
from src.domain.formatting import FieldValue
from src.domain.months import month_bounds, month_of
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.split_rules import check_owner_shares, check_payer_percentage


class Unset(Enum):
    UNSET = "UNSET"


@define(frozen=True, slots=True)
class BulkUpdateTransactionsCommand:
    transaction_ids: list[UUID]
    date: date | None = None
    amount: Decimal | None = None
    category: str | None = None
    notes: str | None = None
    tags: tuple[str, ...] | None = None
    payer_percentage: int | Unset = field(default=Unset.UNSET)
    household: bool | Unset = field(default=Unset.UNSET)
    is_excluded: bool | Unset = field(default=Unset.UNSET)
    # Joint rows only. None clears the value.
    depositor_person_id: UUID | Unset | None = field(default=Unset.UNSET)
    owner_shares: Mapping[UUID, int] | Unset | None = field(default=Unset.UNSET)
    edited_by_person_id: UUID | None = None


@define(frozen=True, slots=True)
class BulkUpdateTransactionsResult:
    updated_transactions: list[Transaction]
    edits: list[TransactionEdit]
    updated_count: int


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
    if not isinstance(command.payer_percentage, Unset):
        updates["payer_percentage"] = command.payer_percentage
    if not isinstance(command.household, Unset):
        updates["household"] = command.household
    if not isinstance(command.is_excluded, Unset):
        updates["is_excluded"] = command.is_excluded
    if not isinstance(command.depositor_person_id, Unset):
        updates["depositor_person_id"] = command.depositor_person_id
    if not isinstance(command.owner_shares, Unset):
        updates["owner_shares"] = command.owner_shares
    return updates


def _preserve_originals(updates: dict[str, FieldValue], tx: Transaction) -> None:
    if "date" in updates and updates["date"] != tx.date and tx.original_date is None:
        updates["original_date"] = tx.date
    if (
        "amount" in updates
        and updates["amount"] != tx.amount
        and tx.original_amount is None
    ):
        updates["original_amount"] = tx.amount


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
    if not isinstance(command.payer_percentage, Unset):
        as_validation_error(check_payer_percentage, command.payer_percentage)


_JOINT_ONLY_FIELDS = ("depositor_person_id", "owner_shares")


def validate_bulk_changes(
    updates: Mapping[str, FieldValue],
    transactions: Iterable[Transaction],
    couple: Collection[UUID],
) -> None:
    """Reject a change a row's account does not allow.

    A joint row has no payer: its split is its owner shares, and it is
    always household. Only a joint row has a depositor or owner shares,
    and they name the couple. The chat assistant runs this check when it
    proposes a change, and the use case again when it applies one.
    """
    rows = list(transactions)
    if any(f in updates for f in _JOINT_ONLY_FIELDS) and not all(
        map(is_joint_row, rows)
    ):
        raise ValidationError(
            "Only a joint-account row has a depositor or owner shares"
        )
    if "payer_percentage" in updates:
        reject_joint_rows(rows, NO_PAYER_SPLIT)
    if updates.get("household") is False:
        reject_joint_rows(rows, "A joint-account row is always household")
    depositor = updates.get("depositor_person_id")
    if depositor is not None and depositor not in couple:
        raise ValidationError(f"Depositor {depositor} is not one of the couple")
    shares = updates.get("owner_shares")
    if isinstance(shares, Mapping):
        as_validation_error(check_owner_shares, shares, couple)


async def apply_bulk_transaction_updates(
    uow: UnitOfWorkProtocol, command: BulkUpdateTransactionsCommand
) -> BulkUpdateTransactionsResult:
    """Change the fields on the rows, without committing.

    A caller that composes several changes into one atomic change (the chat
    assistant's combined tag and field update) commits once at the end.
    """
    updates = _collect_updates(command)
    _validate_command(command, updates)

    transactions = await fetch_and_validate(uow, command.transaction_ids)
    couple = [p.id for p in await uow.persons.get_all()]
    validate_bulk_changes(updates, transactions.values(), couple)

    if "date" in updates:
        tx = transactions[command.transaction_ids[0]]
        new_date = updates["date"]
        if new_date != tx.date and isinstance(new_date, date):
            await assert_months_open(uow, [month_of(new_date)])

    all_edits: list[TransactionEdit] = []
    updated_transactions: list[Transaction] = []
    now = datetime.now(UTC)
    uses_immutable_fields = "date" in updates or "amount" in updates

    for tx_id in command.transaction_ids:
        tx = transactions[tx_id]
        tx_updates = dict(updates)
        _preserve_originals(tx_updates, tx)

        field_values: tuple[tuple[str, FieldValue], ...] = (
            ("date", tx.date),
            ("amount", tx.amount),
            ("category", tx.category),
            ("notes", tx.notes),
            ("tags", tx.tags),
            ("payer_percentage", tx.payer_percentage),
            ("household", tx.household),
            ("is_excluded", tx.is_excluded),
            ("depositor_person_id", tx.depositor_person_id),
            ("owner_shares", tx.owner_shares),
        )
        edits = [
            e
            for name, old in field_values
            if name in tx_updates
            and (
                e := compute_edit(
                    tx,
                    name,
                    old,
                    tx_updates[name],
                    now=now,
                    edited_by_person_id=command.edited_by_person_id,
                )
            )
        ]
        if not edits:
            continue

        all_edits.extend(edits)
        updated_tx: Transaction = evolve(tx, **tx_updates)
        updated_transactions.append(updated_tx)

        if uses_immutable_fields:
            await uow.transactions.update_all_fields(updated_tx)
        else:
            await uow.transactions.update_mutable_fields(updated_tx)

    if all_edits:
        await uow.transaction_edits.save_batch(all_edits)

    return BulkUpdateTransactionsResult(
        updated_transactions=updated_transactions,
        edits=all_edits,
        updated_count=len(updated_transactions),
    )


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


def _add_tags(existing: tuple[str, ...], new_tags: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*existing, *new_tags]))


def _remove_tags(existing: tuple[str, ...], remove: set[str]) -> tuple[str, ...]:
    return tuple(t for t in existing if t.lower() not in remove)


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

    transactions = await fetch_and_validate(uow, command.transaction_ids)

    edits: list[TransactionEdit] = []
    now = datetime.now(UTC)
    updated_count = 0
    normalized_tags = [t.lower() for t in command.tags]
    remove_set = set(normalized_tags)

    for tx_id in command.transaction_ids:
        tx = transactions[tx_id]

        if command.action == TagAction.ADD:
            new_tags = _add_tags(tx.tags, normalized_tags)
        else:
            new_tags = _remove_tags(tx.tags, remove_set)
        check_area_tags(new_tags)

        edit = compute_edit(
            tx,
            "tags",
            tx.tags,
            new_tags,
            now=now,
            edited_by_person_id=command.edited_by_person_id,
        )
        if edit is None:
            continue

        edits.append(edit)
        updated: Transaction = evolve(tx, tags=new_tags)
        await uow.transactions.update_mutable_fields(updated)
        updated_count += 1

    if edits:
        await uow.transaction_edits.save_batch(edits)

    return updated_count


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

    ids = [entry.transaction_id for entry in splits]
    transactions = await fetch_and_validate(uow, ids)
    reject_joint_rows(transactions.values(), NO_PAYER_SPLIT)

    now = datetime.now(UTC)
    edits = [
        edit
        for entry in splits
        if (
            edit := compute_edit(
                transactions[entry.transaction_id],
                "payer_percentage",
                transactions[entry.transaction_id].payer_percentage,
                entry.payer_percentage,
                now=now,
                edited_by_person_id=edited_by_person_id,
            )
        )
    ]

    for entry in splits:
        tx = transactions[entry.transaction_id]
        if tx.payer_percentage == entry.payer_percentage:
            continue
        updated = evolve(tx, payer_percentage=entry.payer_percentage)
        await uow.transactions.update_mutable_fields(updated)

    if edits:
        await uow.transaction_edits.save_batch(edits)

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
    edits, upload = await asyncio.gather(
        uow.transaction_edits.get_by_transaction_id(transaction_id),
        uow.uploads.get_by_id(tx.upload_id),
    )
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

    year: int = field(validator=positive_int)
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
