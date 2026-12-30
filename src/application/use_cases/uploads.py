"""Each partner's Monarch CSV imports: the preview, the import, and the history."""

from collections.abc import Callable
from datetime import UTC, date, datetime
from decimal import Decimal
import hashlib
import uuid
from uuid import UUID

import attrs
from attrs import define, field
from structlog.stdlib import get_logger

from src.application.use_cases._shared.entity_lookup import require_by_id
from src.application.use_cases._shared.finalization import (
    assert_months_open,
    months_of,
)
from src.application.use_cases._shared.reconciliation_context import (
    load_reconciliation_context,
)
from src.application.use_cases._shared.transactions import (
    classify_against_existing,
    delete_transactions_with_links,
    parse_file,
)
from src.domain.advances import is_uncounted_advance
from src.domain.categories import (
    find_all_unmapped_categories,
    find_new_categories,
)
from src.domain.dedup import ClassifiedTransaction, FieldDiff
from src.domain.entities.account import Account
from src.domain.entities.category import Category
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.entities.upload import Upload
from src.domain.filters import is_joint_row
from src.domain.parsing.importer import ParseResult, accounts_named_by
from src.domain.parsing.monarch_csv import MONARCH_IMPORTER
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol
from src.domain.validators import not_blank


@define(frozen=True, slots=True)
class UploadHistoryEntry:
    upload_id: UUID
    person_id: UUID
    person_name: str
    filename: str
    uploaded_at: datetime
    transaction_count: int
    household_count: int
    date_range_start: date | None
    date_range_end: date | None


async def get_upload_history(uow: UnitOfWorkProtocol) -> list[UploadHistoryEntry]:
    """Every import, with its partner and its row counts."""
    name_by_id = {p.id: p.name for p in await uow.persons.get_all()}
    return [
        UploadHistoryEntry(
            upload_id=row.upload.id,
            person_id=row.upload.person_id,
            person_name=name_by_id.get(row.upload.person_id, "Unknown"),
            filename=row.upload.filename,
            uploaded_at=row.upload.uploaded_at,
            transaction_count=row.transaction_count,
            household_count=row.household_count,
            date_range_start=row.date_range_start,
            date_range_end=row.date_range_end,
        )
        for row in await uow.uploads.get_all_with_transaction_counts()
    ]


logger = get_logger()

_SENTINEL_UPLOAD_ID = uuid.UUID(int=0)


@define(frozen=True, slots=True)
class PreviewCsvCommand:
    data: bytes = field(validator=not_blank)
    person_id: uuid.UUID


@define(frozen=True, slots=True)
class PreviewTransaction:
    date: date
    merchant: str
    category: str
    amount: Decimal
    household: bool
    payer_percentage: int
    is_joint: bool


@define(frozen=True, slots=True)
class ChangedTransaction:
    existing_id: uuid.UUID
    incoming: PreviewTransaction
    existing: PreviewTransaction
    diffs: list[FieldDiff]


@define(frozen=True, slots=True)
class PreviewCsvResult:
    new_transactions: list[PreviewTransaction]
    unchanged_count: int
    changed_transactions: list[ChangedTransaction]
    removed_transactions: list[PreviewTransaction]
    skipped_adjustment_count: int
    unmapped_categories: list[str]
    # Advances in a category that is no spending: neither spending nor owed.
    uncounted_advances: list[PreviewTransaction]


def _to_preview(tx: Transaction) -> PreviewTransaction:
    return PreviewTransaction(
        date=tx.date,
        merchant=tx.merchant,
        category=tx.category,
        amount=tx.amount,
        household=tx.household,
        payer_percentage=tx.payer_percentage,
        is_joint=is_joint_row(tx),
    )


async def _read_file(
    uow: UnitOfWorkProtocol, data: bytes, person_id: UUID, upload_id: UUID
) -> tuple[Person, list[Account], ParseResult]:
    """The uploader, every account, and the file parsed for the uploader."""
    person = await require_by_id(uow.persons.get_by_id, person_id, "Person")
    accounts = await uow.accounts.get_all()
    parsed = await parse_file(
        uow, data, person_id=person_id, upload_id=upload_id, accounts=accounts
    )
    return person, accounts, parsed


async def preview_csv(
    uow: UnitOfWorkProtocol, command: PreviewCsvCommand
) -> PreviewCsvResult:
    """What importing a partner's Monarch CSV would add, change, and remove. Nothing is
    saved."""
    person, accounts, parsed = await _read_file(
        uow, command.data, command.person_id, _SENTINEL_UPLOAD_ID
    )
    incoming = parsed.transactions
    ctx = await load_reconciliation_context(uow)
    unmapped = find_all_unmapped_categories(
        ctx.categories, {tx.category for tx in incoming}
    )
    classified, existing, removed = await classify_against_existing(
        incoming, command.person_id, accounts, uow
    )
    existing_by_id = {e.id: e for e in existing}

    new_txs = [_to_preview(c.incoming) for c in classified if c.status == "new"]
    unchanged_count = sum(1 for c in classified if c.status == "unchanged")
    changed_txs = [
        ChangedTransaction(
            existing_id=c.existing_id,  # type: ignore[arg-type]
            incoming=_to_preview(c.incoming),
            existing=_to_preview(existing_by_id[c.existing_id]),  # type: ignore[index]
            diffs=list(c.diffs),
        )
        for c in classified
        if c.status == "changed"
    ]

    logger.info(
        "csv_previewed",
        transaction_count=len(incoming),
        new=len(new_txs),
        unchanged=unchanged_count,
        changed=len(changed_txs),
        removed=len(removed),
        person=person.name,
    )

    return PreviewCsvResult(
        new_transactions=new_txs,
        unchanged_count=unchanged_count,
        changed_transactions=changed_txs,
        removed_transactions=[_to_preview(tx) for tx in removed],
        skipped_adjustment_count=parsed.skipped_adjustment_count,
        unmapped_categories=unmapped,
        uncounted_advances=[
            _to_preview(tx)
            for tx in incoming
            if is_uncounted_advance(tx, ctx.non_spending_categories)
        ],
    )


logger = get_logger()

type ProgressCallback = Callable[[int, int, str], None]


def _noop_progress(_current: int, _total: int, _detail: str) -> None:
    pass


@define(frozen=True, slots=True)
class UploadCsvCommand:
    data: bytes = field(validator=not_blank)
    person_id: uuid.UUID
    filename: str = field(validator=not_blank)
    accepted_change_ids: frozenset[uuid.UUID] = frozenset()


@define(frozen=True, slots=True)
class UploadCsvResult:
    upload_id: uuid.UUID
    filename: str
    new_count: int
    updated_count: int
    skipped_count: int
    removed_count: int
    skipped_adjustment_count: int
    unmapped_categories: list[str]
    warnings: list[str]


async def _ensure_categories(
    uow: UnitOfWorkProtocol, incoming: list[Transaction]
) -> list[str]:
    """Auto-create unknown categories (group_id=None); return unmapped names."""
    categories = await uow.categories.get_all()
    names = {tx.category for tx in incoming}
    if new := find_new_categories(categories, names):
        await uow.categories.save_batch([
            Category(id=uuid.uuid4(), name=name, group_id=None) for name in new
        ])
    return find_all_unmapped_categories(categories, names)


@define(frozen=True, slots=True)
class _Partition:
    """Outcome of splitting classified rows for a re-upload.

    `updated_existing` carries the *stored* rows behind each accepted update —
    their current `date` (which may differ from the CSV date after an in-app
    edit) is needed to guard the right period against finalization.
    """

    new_txs: list[Transaction]
    updated_txs: list[Transaction]
    updated_existing: list[Transaction]
    skipped_count: int


def _partition_changes(
    classified: list[ClassifiedTransaction],
    accepted_change_ids: frozenset[uuid.UUID],
    upload_id: uuid.UUID,
    existing_by_id: dict[uuid.UUID, Transaction],
) -> _Partition:
    """Split classified rows into new / accepted-updates / skipped in one pass."""
    new_txs: list[Transaction] = []
    updated_txs: list[Transaction] = []
    updated_existing: list[Transaction] = []
    skipped_count = 0
    for c in classified:
        if c.status == "new":
            new_txs.append(c.incoming)
        elif c.status == "unchanged":
            skipped_count += 1
        else:  # changed
            existing = existing_by_id.get(c.existing_id) if c.existing_id else None
            if existing is not None and c.existing_id in accepted_change_ids:
                updated_txs.append(
                    attrs.evolve(c.incoming, id=c.existing_id, upload_id=upload_id)
                )
                updated_existing.append(existing)
            else:
                skipped_count += 1
    return _Partition(new_txs, updated_txs, updated_existing, skipped_count)


async def upload_csv(
    uow: UnitOfWorkProtocol,
    command: UploadCsvCommand,
    on_progress: ProgressCallback = _noop_progress,
) -> UploadCsvResult:
    """Import a partner's Monarch CSV: add the new rows, apply the accepted changes, and
    remove the rows gone from it."""
    on_progress(1, 4, "Parsing CSV")

    upload_id = uuid.uuid4()
    person, accounts, parsed = await _read_file(
        uow, command.data, command.person_id, upload_id
    )
    incoming = parsed.transactions

    classified, existing, removed = await classify_against_existing(
        incoming, command.person_id, accounts, uow
    )
    partition = _partition_changes(
        classified,
        command.accepted_change_ids,
        upload_id,
        {e.id: e for e in existing},
    )

    # Guard every month the upload touches by the row's CURRENT date:
    # removed rows and in-app date-edited updates can live in a month
    # with no incoming rows (date moved across the period boundary).
    await assert_months_open(
        uow,
        months_of([*incoming, *removed, *partition.updated_existing]),
    )

    on_progress(2, 4, "Classifying transactions")

    unmapped = await _ensure_categories(uow, incoming)

    on_progress(3, 4, f"Saving {len(classified)} transactions")

    upload = Upload(
        id=upload_id,
        person_id=command.person_id,
        filename=command.filename,
        uploaded_at=datetime.now(UTC),
        importer=MONARCH_IMPORTER,
        content_sha256=hashlib.sha256(command.data).hexdigest(),
    )
    await uow.uploads.save(upload)

    new_txs = partition.new_txs
    updated_txs = partition.updated_txs
    skipped_count = partition.skipped_count
    if new_txs:
        await uow.accounts.add_missing(accounts_named_by(new_txs))
        await uow.transactions.save_batch(new_txs)
    if updated_txs:
        await uow.transactions.update_mutable_fields_batch(updated_txs)

    warnings = await delete_transactions_with_links(uow, removed)

    await uow.commit()
    on_progress(4, 4, "Complete")

    logger.info(
        "csv_uploaded",
        filename=command.filename,
        new=len(new_txs),
        updated=len(updated_txs),
        skipped=skipped_count,
        removed=len(removed),
        person=person.name,
    )

    return UploadCsvResult(
        upload_id=upload_id,
        filename=command.filename,
        new_count=len(new_txs),
        updated_count=len(updated_txs),
        skipped_count=skipped_count,
        removed_count=len(removed),
        skipped_adjustment_count=parsed.skipped_adjustment_count,
        unmapped_categories=unmapped,
        warnings=warnings,
    )
