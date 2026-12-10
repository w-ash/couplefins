"""Vulture whitelist — false positives that survive config-level suppression.

Each entry explains why the code appears unused to Vulture but is consumed
at runtime by a framework, serialization, or test harness.

Vulture only parses this file, so the TYPE_CHECKING guard costs nothing —
but it keeps the module importable: several entries (Pydantic fields,
TypedDict keys) raise AttributeError on class-level access at runtime.
"""

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    # --- StrEnum members: consumed via Pydantic serialization/deserialization ---

    from src.application.use_cases.bulk_modify_tags import TagAction

    TagAction.REMOVE  # deserialized from API request body

    # --- Auth result fields: constructed in use case, consumed by route handler ---

    from src.application.use_cases.auth.change_password import ChangePasswordResult
    from src.application.use_cases.auth.reset_partner_password import (
        ResetPartnerPasswordResult,
    )

    ChangePasswordResult.success  # returned from change-password use case
    ResetPartnerPasswordResult.success  # returned from reset-partner-password use case

    # --- attrs Result fields: constructed in use case, consumed by caller ---

    from src.application.use_cases.seed_category_groups import SeedCategoryGroupsResult

    SeedCategoryGroupsResult.groups_created  # returned from startup seeder
    SeedCategoryGroupsResult.categories_created

    from src.application.use_cases.seed_settlement_merchants import (
        SeedSettlementMerchantsResult,
    )

    SeedSettlementMerchantsResult.merchants_created  # returned from startup seeder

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

    HealthResponse.version  # serialized to JSON in GET /health
    HealthResponse.schema_version
    HealthResponse.schema_ok
    HealthResponse.database_host
    HealthResponse.database_mode
    HealthResponse.chat_available

    # --- Domain functions: tested + public API, not yet wired into a use case ---

    from src.domain.export.adjustments import assert_adjustments_zero_sum
    from src.domain.insights import compute_trailing_average
    from src.domain.reconciliation import compute_net_position

    assert_adjustments_zero_sum  # zero-sum invariant, tested in test_adjustments.py
    compute_trailing_average  # tested in test_insights.py, planned for future Insights enhancements
    compute_net_position  # independent cross-check for the ledger invariants in test_ledger.py
    # --- Test-only utility: called from tests/integration/conftest.py ---

    from src.config.settings import reset_settings

    reset_settings  # resets settings cache between tests

    # --- Pydantic BaseModel fields: serialized to JSON by FastAPI ---

    from src.interface.api.schemas.settlements import (
        PayerGroupSplitSummaryResponse,
        PayerSplitSummaryResponse,
    )

    PayerSplitSummaryResponse.fronted  # serialized in GET /settle-up
    PayerSplitSummaryResponse.their_share
    PayerSplitSummaryResponse.partner_share
    PayerGroupSplitSummaryResponse.fronted
    PayerGroupSplitSummaryResponse.their_share
    PayerGroupSplitSummaryResponse.partner_share

    # --- TypedDict fields: consumed by type checker + dict access ---

    from src.application.chat.voices import VoiceDict

    VoiceDict.voice_examples  # accessed via dict["voice_examples"] in system_prompt.py
    VoiceDict.rules  # accessed via dict["rules"] in system_prompt.py

    # --- Chat capability registry: consumed by the parity contract test ---

    from src.application.chat.registry import (
        BLACKLISTED_USE_CASES,
        INTERNAL_USE_CASES,
        MECHANICALLY_EXCLUDED_USE_CASES,
        ToolSpec,
    )

    # ToolSpec.use_cases is parity accounting, asserted in
    # tests/unit/application/chat/test_registry_parity.py.
    ToolSpec.use_cases
    BLACKLISTED_USE_CASES
    INTERNAL_USE_CASES
    MECHANICALLY_EXCLUDED_USE_CASES
    from src.interface.api.schemas.reconciliation import TransactionResponse

    TransactionResponse.is_transfer  # response field — serialized, read by the web client
    TransactionResponse.is_income  # response field — serialized, read by the web client

    # --- House records: read by name when HouseResponse validates from attributes;
    # the same-named response fields are serialized to JSON in GET /house ---

    from src.domain.house import (
        ActivityRow,
        Bucket,
        HouseFigures,
        LoanFigures,
        ObligationFigures,
        SharesSection,
    )

    HouseFigures.as_of
    HouseFigures.put_in
    HouseFigures.loans
    HouseFigures.set_aside
    HouseFigures.recent_activity
    SharesSection.total_capital
    LoanFigures.rate_percent
    ObligationFigures.is_estimate
    ObligationFigures.due
    Bucket.difference
    ActivityRow.account_name

    # --- Loan balance parts: the invariants that the balance and its payment
    # splits add up are asserted in tests/unit/domain/test_loans.py ---

    from src.domain.loans import LoanBalance

    LoanBalance.principal_paid
    LoanBalance.interest_paid

    # --- Service token response fields: serialized by FastAPI ---

    from src.interface.api.schemas.tokens import TokenResponse

    TokenResponse.long_lived

    # --- Work tracker response fields: serialized by FastAPI ---

    from src.interface.api.routes.health import HealthResponse
    from src.interface.api.schemas.work import WorkItemResponse

    HealthResponse.tracker_open
    WorkItemResponse.blocker_ids
    WorkItemResponse.area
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
    ExportCapture.captured_at
    ExportCapture.filed_as
    ExportCapture.dismissed_reason
    ExportResponse.exported_at
    ExportResponse.captures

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
