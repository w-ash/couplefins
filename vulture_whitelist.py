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
    DashboardResponse.current_month_transaction_count

    # --- HTMLParser callbacks: called by HTMLParser.feed ---

    from src.interface.api.security_headers import _InlineScripts

    _InlineScripts.handle_starttag
    _InlineScripts.handle_endtag
    _InlineScripts.handle_data

    from src.interface.api.schemas.persons import PersonResponse

    PersonResponse.apple_linked  # serialized to JSON in GET /auth/me

    from src.interface.api.routes.health import HealthResponse

    HealthResponse.schema_version
    HealthResponse.schema_ok
    HealthResponse.database_host
    HealthResponse.database_mode
    HealthResponse.chat_available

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

    # --- Home response fields: serialized by FastAPI ---

    from src.interface.api.schemas.home import ItemResponse

    ItemResponse.blocker_ids
    ItemResponse.place_ids

    # --- Home export fields: serialized by FastAPI for the read-only copy ---

    from src.interface.api.schemas.home_export import (
        ExportCapture,
        ExportItem,
        ExportParty,
        ExportPlace,
        ExportResponse,
    )

    ExportItem.blocked_by
    ExportItem.booked
    ExportCapture.filed_as
    ExportResponse.exported_at
    ExportItem.waiting_on
    ExportItem.firm_due_set_by
    ExportItem.merged_into
    ExportParty.member_of
    ExportParty.reach_by
    ExportParty.referred_by
    ExportPlace.part_of

    # --- MCP tool arguments: read by name from model_dump ---

    from src.interface.mcp.agent_tools import PartyArgs, PlaceArgs

    PartyArgs.member_of
    PartyArgs.reach_by
    PartyArgs.referred_by
    PlaceArgs.part_of

    # --- Read API fields: serialized by FastAPI for outside readers ---

    from src.interface.api.schemas.read_api import ReadMetaResponse, ReadTransaction

    ReadMetaResponse.api_version
    ReadMetaResponse.app_version
    ReadTransaction.import_id

    # --- Fields read by name when a response model validates from attributes
    # (`Response.model_validate`); the response's same-named field is serialized ---

    from src.application.use_cases.dashboard import MonthHistoryEntry
    from src.application.use_cases.home.history import (
        History,
        HistoryEntry,
        MovedWords,
    )
    from src.application.use_cases.home.notices import NoticeSection
    from src.application.use_cases.read_api import PersonShare
    from src.application.use_cases.uploads import (
        PreviewCsvResult,
        PreviewTransaction,
        UploadCsvResult,
    )
    from src.domain.insights import GroupComparison, SpendingFlowCell
    from src.domain.ledger import LedgerMonth

    MonthHistoryEntry.total_all_spending
    PersonShare.percentage
    PreviewTransaction.is_joint
    PreviewCsvResult.new_transactions
    PreviewCsvResult.changed_transactions
    PreviewCsvResult.removed_transactions
    UploadCsvResult.new_count
    UploadCsvResult.removed_count
    MovedWords.agent_value
    MovedWords.current_value
    HistoryEntry.headline
    History.agents_note
    NoticeSection.heading  # also NoticeSectionOut.heading, by name
    GroupComparison.current_month_amount
    GroupComparison.trailing_average
    SpendingFlowCell.source_kind
    SpendingFlowCell.source_person_id
    LedgerMonth.runs_against_year

    # --- The Home reads: worded on the server, read by Pydantic from attributes ---

    from src.application.use_cases.home.pages import PageCount, PickerChoice, Pickers
    from src.application.use_cases.home.record import ListEntry, OptionLine, TreeBlocker
    from src.application.use_cases.home.table import (
        Action,
        Cell,
        Column,
        Group,
        ListRead,
        Picker,
        Row,
        Write,
    )
    from src.interface.api.routes.home_reads import _Words
    from src.interface.api.schemas.home_reads import (
        ActionOut,
        CellOut,
        ColumnOut,
        GroupOut,
        ItemFormOut,
        ListEntryOut,
        ListResponse,
        OptionOut,
        PageCountOut,
        PartyFormOut,
        PickerChoiceOut,
        PickerOut,
        PickersResponse,
        PlaceFormOut,
        RowOut,
        TreeBlockerOut,
        WriteOut,
    )

    for read in (Write, WriteOut):
        read.date_kind
    for read in (Picker, PickerOut):
        read.choices
        read.pickers_key
        read.why_required
        read.source_required
    for read in (Action, ActionOut):
        read.target_id
        read.primary
        read.expect_status
    for read in (TreeBlocker, TreeBlockerOut):
        read.broken
    for read in (Row, RowOut):
        read.can_select
        read.can_drag
        read.has_children
    for read in (Column, ColumnOut):
        read.sortable
        read.grouped
    for read in (PageCount, PageCountOut):
        read.attention
    for read in (Group, GroupOut):
        read.add_defaults
    GroupOut.add_allowed
    for read in (ListRead, ListResponse):
        read.next_cursor
        read.is_order
        read.sorted_words
    for read in (Pickers, PickersResponse):
        read.priorities
    for read in (OptionLine, OptionOut):
        read.work_words
    for form in (ItemFormOut, PartyFormOut, PlaceFormOut):
        form.form_kind
    for read in (Cell, CellOut, ListEntry, ListEntryOut, PickerChoice, PickerChoiceOut):
        read.avatar
    _Words.regex  # Starlette matches a path part by it
