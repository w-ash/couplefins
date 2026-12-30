from datetime import date, datetime
from uuid import UUID

from src.interface.api.schemas.types import MoneyField, Response


class UploadHistoryEntryResponse(Response):
    upload_id: UUID
    person_id: UUID
    person_name: str
    filename: str
    uploaded_at: datetime
    transaction_count: int
    household_count: int
    date_range_start: date | None
    date_range_end: date | None


class UploadHistoryResponse(Response):
    entries: list[UploadHistoryEntryResponse]


class PreviewTransactionResponse(Response):
    date: date
    merchant: str
    category: str
    amount: MoneyField
    household: bool
    payer_percentage: int
    is_joint: bool


class FieldDiffResponse(Response):
    field_name: str
    old_value: str
    new_value: str


class ChangedTransactionResponse(Response):
    existing_id: UUID
    incoming: PreviewTransactionResponse
    existing: PreviewTransactionResponse
    diffs: list[FieldDiffResponse]


class PreviewUploadResponse(Response):
    new_transactions: list[PreviewTransactionResponse]
    unchanged_count: int
    changed_transactions: list[ChangedTransactionResponse]
    removed_transactions: list[PreviewTransactionResponse]
    skipped_adjustment_count: int
    unmapped_categories: list[str]
    uncounted_advances: list[PreviewTransactionResponse]


class UploadSummaryResponse(Response):
    upload_id: UUID
    filename: str
    new_count: int
    updated_count: int
    skipped_count: int
    removed_count: int
    skipped_adjustment_count: int
    unmapped_categories: list[str]
    warnings: list[str]
