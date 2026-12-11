"""Vulture whitelist — false positives that survive config-level suppression.

Each entry explains why the code appears unused to Vulture but is consumed
at runtime by a framework, serialization, or test harness.

Vulture only parses this file, so the TYPE_CHECKING guard costs nothing —
but it keeps the module importable: several entries (Pydantic fields,
TypedDict keys) raise AttributeError on class-level access at runtime.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # --- Pydantic BaseModel fields: serialized to JSON by FastAPI ---

    from src.interface.api.schemas.dashboard import DashboardResponse

    DashboardResponse.current_month_year  # response fields — serialized, never accessed as attributes
    DashboardResponse.current_month_month
    DashboardResponse.current_month_total_household_spending
    DashboardResponse.current_month_net_household_spending
    DashboardResponse.current_month_transaction_count
    DashboardResponse.current_month_person_summaries
    DashboardResponse.current_month_settlement

    from src.interface.api.schemas.auth import AuthPersonResponse

    AuthPersonResponse.has_password  # serialized to JSON in GET /auth/persons

    from src.interface.api.schemas.persons import PersonResponse

    PersonResponse.apple_linked  # serialized to JSON in GET /auth/me

    from src.interface.api.routes.health import HealthResponse

    HealthResponse.schema_version
    HealthResponse.schema_ok
    HealthResponse.database_host
    HealthResponse.database_mode
    HealthResponse.chat_available

    # --- Test-only utility: called from tests/integration/conftest.py ---

    from src.config.settings import reset_settings

    reset_settings  # resets settings cache between tests

    # --- Pydantic BaseModel fields: serialized to JSON by FastAPI ---

    from src.interface.api.schemas.settlements import PayerSplitSummaryResponse

    PayerSplitSummaryResponse.fronted  # serialized in GET /settle-up
    PayerSplitSummaryResponse.their_share
    PayerSplitSummaryResponse.partner_share

    # --- TypedDict fields: consumed by type checker + dict access ---

    from src.application.chat.voices import VoiceDict

    VoiceDict.voice_examples  # accessed via dict["voice_examples"] in system_prompt.py
    VoiceDict.rules  # accessed via dict["rules"] in system_prompt.py

    # --- Chat capability registry: consumed by the parity contract test ---

    from src.application.chat.registry import NOT_IN_CHAT, ToolSpec

    # ToolSpec.use_cases is parity accounting, asserted in
    # tests/unit/application/chat/test_registry_parity.py.
    ToolSpec.use_cases
    NOT_IN_CHAT
    from src.interface.api.schemas.reconciliation import TransactionResponse

    TransactionResponse.is_transfer  # response field — serialized, read by the web client
    TransactionResponse.is_income  # response field — serialized, read by the web client

    # --- House records: read by name when HouseResponse validates from attributes;
    # the same-named response fields are serialized to JSON in GET /house ---

    from src.domain.house import HouseFigures

    HouseFigures.recent_activity

    # --- Loan payment split: the interest part is asserted in tests/unit/domain/test_loans.py ---

    from src.domain.loans import PaymentSplit

    PaymentSplit.interest

    # --- Service token response fields: serialized by FastAPI ---

    from src.interface.api.schemas.tokens import TokenResponse

    TokenResponse.long_lived

    # --- Work tracker response fields: serialized by FastAPI ---

    from src.interface.api.routes.health import HealthResponse
    from src.interface.api.schemas.work import WorkItemResponse

    HealthResponse.tracker_open
    WorkItemResponse.blocker_ids
    WorkItemResponse.baseline_start
    WorkItemResponse.baseline_finish

    # --- Tracker export fields: serialized by FastAPI for the read-only copy ---

    from src.interface.api.schemas.tracker_export import (
        ExportCapture,
        ExportItem,
        ExportResponse,
    )

    ExportItem.blocked_by
    ExportItem.booked
    ExportCapture.filed_as
    ExportResponse.exported_at

    from src.interface.api.schemas.work import FirstViewLine, FirstViewResponse

    FirstViewLine.project_id
    FirstViewLine.project_title
    FirstViewResponse.priority_list_id
    FirstViewResponse.priority_list_writer_id
    FirstViewResponse.priority_list_written_at

    # --- Read API fields: serialized by FastAPI for outside readers ---

    from src.interface.api.schemas.read_api import ReadMetaResponse, ReadTransaction

    ReadMetaResponse.api_version
    ReadMetaResponse.app_version
    ReadTransaction.import_id

    # --- Fields read by name when a response model validates from attributes
    # (`Response.model_validate`); the response's same-named field is serialized ---

    from src.application.use_cases.dashboard import MonthHistoryEntry
    from src.application.use_cases.read_api import PersonShare
    from src.application.use_cases.uploads import (
        PreviewCsvResult,
        PreviewTransaction,
        UploadCsvResult,
    )
    from src.application.use_cases.work.held import UndoResult
    from src.application.use_cases.work.import_batch import ImportResult
    from src.application.use_cases.work.notices import NoticeSection
    from src.domain.insights import GroupComparison, SpendingFlowCell
    from src.domain.ledger import LedgerMonth

    MonthHistoryEntry.settlement_from_person_id
    MonthHistoryEntry.settlement_to_person_id
    MonthHistoryEntry.is_settled
    MonthHistoryEntry.total_all_spending
    PersonShare.percentage
    PreviewTransaction.is_joint
    PreviewCsvResult.new_transactions
    PreviewCsvResult.changed_transactions
    PreviewCsvResult.removed_transactions
    UploadCsvResult.new_count
    UploadCsvResult.removed_count
    UndoResult.undone
    UndoResult.agent_value
    UndoResult.current_value
    UndoResult.restored_value
    ImportResult.unchanged
    NoticeSection.heading
    GroupComparison.current_month_amount
    GroupComparison.trailing_average
    SpendingFlowCell.source_kind
    SpendingFlowCell.source_person_id
    LedgerMonth.runs_against_year

    # --- TEMPORARY (F6): remove when the slices adopt these ---

    from src.interface.api.schemas.types import Month, Year

    Year  # S2/S4 adopt at year query params and schemas
    Month
