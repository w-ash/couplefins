import collections
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import io
import uuid

from src.domain.advances import with_advance_split
from src.domain.constants import (
    ADJUSTMENT_TAG,
    HOUSEHOLD_TAG,
    RESERVED_TAGS,
    SETTLEMENT_TAG,
    SHARED_TAGS,
    SPLIT_TAG_PATTERN,
    SplitDefaults,
)
from src.domain.entities.account import joint_account_id, personal_account_id
from src.domain.entities.transaction import Transaction
from src.domain.exceptions import ValidationError
from src.domain.joint import as_joint_row
from src.domain.money import check_money
from src.domain.parsing.importer import ImportContext, ParseResult

REQUIRED_COLUMNS = {
    "Date",
    "Merchant",
    "Category",
    "Account",
    "Original Statement",
    "Notes",
    "Amount",
    "Tags",
}

MAX_ROW_ERRORS = 25


def _validate_headers(reader: csv.DictReader[str]) -> None:
    if reader.fieldnames is None:
        raise ValidationError("CSV is empty or has no headers")
    missing = REQUIRED_COLUMNS - set(reader.fieldnames)
    if missing:
        raise ValidationError(
            f"CSV missing required columns: {', '.join(sorted(missing))}"
        )


def _parse_amount_and_date(
    row: dict[str, str], row_num: int, errors: list[str]
) -> tuple[Decimal, date] | None:
    """Validate the money cells; append a row error and return None on failure.

    Truncated rows (fewer columns than headers) surface as None values —
    csv.DictReader fills missing fields with None. TypeError from
    Decimal(None)/fromisoformat(None) must be a row error, not a 500.
    """
    merchant = row.get("Merchant") or "?"

    try:
        amount = Decimal(row["Amount"])
    except InvalidOperation, ValueError, TypeError:
        errors.append(f'Row {row_num} ({merchant}): invalid amount "{row["Amount"]}"')
        return None

    # NaN, Infinity, and a huge exponent construct fine but poison every
    # downstream sum and comparison.
    try:
        check_money(amount)
    except ValueError as e:
        errors.append(f'Row {row_num} ({merchant}): {e} "{row["Amount"][:40]}"')
        return None

    try:
        tx_date = date.fromisoformat(row["Date"])
    except ValueError, TypeError:
        errors.append(f'Row {row_num} ({merchant}): invalid date "{row["Date"]}"')
        return None

    return amount, tx_date


MONARCH_IMPORTER = "monarch_csv"


def parse_monarch_csv(csv_text: str, ctx: ImportContext) -> ParseResult:
    """Parse a Monarch export into the uploader's transactions.

    A tag naming the uploader's partner marks a row spotted. A row whose
    `Account` label is in `ctx.joint_labels` belongs to that joint account
    (`as_joint_row`): it has no payer, is household spending, and is never
    split or a settlement, whatever its tags.
    """
    reader = csv.DictReader(io.StringIO(csv_text))
    _validate_headers(reader)

    occurrence_counter: collections.Counter[tuple[date, Decimal, str, str]] = (
        collections.Counter()
    )
    transactions: list[Transaction] = []
    errors: list[str] = []
    skipped_adjustment_count = 0
    for row_num, row in enumerate(reader, start=2):
        tags = _parse_tags(row["Tags"])

        if ADJUSTMENT_TAG in tags:
            # Re-imported adjustment export rows are derived data, not source.
            skipped_adjustment_count += 1
            continue

        is_settlement = _is_settlement(tags)

        if is_settlement:
            household = False
            payer_percentage = 100
        else:
            household, payer_percentage = _classify(tags, ctx.person_names)

        parsed_cells = _parse_amount_and_date(row, row_num, errors)
        if parsed_cells is None:
            continue
        amount, tx_date = parsed_cells

        base_key = (tx_date, amount, row["Account"], row["Original Statement"])
        occurrence = occurrence_counter[base_key]
        occurrence_counter[base_key] += 1

        transactions.append(
            _on_joint_label(
                Transaction(
                    id=uuid.uuid4(),
                    upload_id=ctx.upload_id,
                    date=tx_date,
                    merchant=row["Merchant"],
                    category=row["Category"],
                    account=row["Account"],
                    account_id=personal_account_id(ctx.payer_person_id, row["Account"]),
                    original_statement=row["Original Statement"],
                    occurrence=occurrence,
                    notes=row["Notes"],
                    amount=amount,
                    tags=tags,
                    payer_person_id=ctx.payer_person_id,
                    payer_percentage=payer_percentage,
                    household=household,
                    is_settlement=is_settlement,
                ),
                ctx,
            )
        )

    if errors:
        displayed = errors[:MAX_ROW_ERRORS]
        if len(errors) > MAX_ROW_ERRORS:
            displayed.append(f"...and {len(errors) - MAX_ROW_ERRORS} more")
        raise ValidationError("\n".join(displayed))

    return ParseResult(
        transactions=transactions,
        skipped_adjustment_count=skipped_adjustment_count,
    )


def parse_monarch_export(data: bytes, ctx: ImportContext) -> ParseResult:
    """Parse the bytes of a Monarch Money transactions export."""
    try:
        csv_text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValidationError(
            "File is not valid UTF-8 text. Monarch exports use UTF-8 — try re-exporting."
        ) from exc
    return parse_monarch_csv(csv_text, ctx)


def _on_joint_label(tx: Transaction, ctx: ImportContext) -> Transaction:
    """The row as its joint account's when its label is marked joint; else
    a personal row, with an advance's split when it is one."""
    if tx.account not in ctx.joint_labels:
        return with_advance_split(tx)
    return as_joint_row(
        tx,
        account_id=joint_account_id(tx.account),
        persons=ctx.persons,
        carry_split=False,
    )


def _parse_tags(tags_str: str) -> tuple[str, ...]:
    if not tags_str or not tags_str.strip():
        return ()
    return tuple(tag.strip().lower() for tag in tags_str.split(",") if tag.strip())


def _is_settlement(tags: tuple[str, ...]) -> bool:
    return any(tag.lower() == SETTLEMENT_TAG for tag in tags)


def _classify(tags: tuple[str, ...], person_names: frozenset[str]) -> tuple[bool, int]:
    """Classify a transaction from its tags into (household, payer_percentage).

    household is set by shared/split or household tags — budget relevance.
    sXX is authoritative for payer_percentage in every tag combination except
    an advance (`with_advance_split`): it overrides the defaults implied by
    shared, household, or person-name tags.
    Person-name tags set payer_percentage=0 (spotted) but do NOT imply
    household — a spotted expense is the beneficiary's personal spending.
    """
    lower_tags = [tag.lower() for tag in tags]

    explicit_split = _extract_max_split_percentage(lower_tags)
    has_shared = any(t in SHARED_TAGS for t in lower_tags)
    has_household = HOUSEHOLD_TAG in lower_tags
    has_person_name = _has_person_name_tag(lower_tags, person_names)

    household = has_shared or has_household

    if explicit_split is not None:
        return household, explicit_split

    if has_person_name:
        return household, 0

    if has_shared:
        return True, SplitDefaults.DEFAULT_PAYER_PERCENTAGE

    if has_household:
        return True, 100

    return False, 100


def _extract_max_split_percentage(lower_tags: list[str]) -> int | None:
    """Return the max sXX value from tags, or None if no valid sXX tags."""
    values: list[int] = []
    for tag in lower_tags:
        match = SPLIT_TAG_PATTERN.match(tag)
        if match:
            value = int(match.group(1))
            if 0 <= value <= SplitDefaults.MAX_PAYER_PERCENTAGE:
                values.append(value)
    return max(values) if values else None


def _has_person_name_tag(lower_tags: list[str], person_names: frozenset[str]) -> bool:
    """Check if any tag matches a known person name (excluding reserved tags)."""
    if not person_names:
        return False
    return any(t in person_names and t not in RESERVED_TAGS for t in lower_tags)
