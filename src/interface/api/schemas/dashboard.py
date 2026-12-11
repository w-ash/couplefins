from datetime import datetime
from uuid import UUID

from src.application.use_cases._shared.command_validators import Scope
from src.application.use_cases.dashboard import GetDashboardResult
from src.domain.budget import HealthStatus
from src.domain.ledger import MonthSettlementStatus
from src.interface.api.schemas.ledger import LedgerYearResponse
from src.interface.api.schemas.reconciliation import (
    OwedAmountResponse,
    UploadStatusResponse,
)
from src.interface.api.schemas.types import MoneyField, Response


class MonthHistoryEntryResponse(Response):
    year: int
    month: int
    total_household_spending: MoneyField
    settlement_amount: MoneyField
    settlement_from_person_id: UUID | None
    settlement_to_person_id: UUID | None
    is_finalized: bool
    settlement_status: MonthSettlementStatus
    settlement_remaining: MoneyField  # unpaid balance after applied portions
    settled_at: datetime | None
    total_all_spending: MoneyField | None = None


class PersonalMonthHistoryEntryResponse(Response):
    year: int
    month: int
    total_spending: MoneyField
    household_portion: MoneyField
    own_spending: MoneyField


class BudgetAlertResponse(Response):
    group_id: UUID
    group_name: str
    monthly_budget: MoneyField
    monthly_spent: MoneyField
    health: HealthStatus


class DashboardPersonResponse(Response):
    id: UUID
    name: str


class DashboardResponse(Response):
    scope: Scope
    current_person_id: UUID | None
    current_month_year: int
    current_month_month: int
    current_month_transaction_count: int
    upload_statuses: list[UploadStatusResponse]
    household_spending_month: MoneyField
    household_spending_ytd: MoneyField
    ytd_net_settlement: OwedAmountResponse | None
    ytd_total_settled: MoneyField
    # The dashboard's settlement card renders this row as-is — same shape and
    # same numbers as the Settle Up hero for that year.
    settlement_year: LedgerYearResponse
    month_history: list[MonthHistoryEntryResponse]
    persons: list[DashboardPersonResponse]
    unmapped_categories: list[str]
    is_finalized: bool
    finalized_at: datetime | None
    # Personal scope
    my_spending_month: MoneyField | None = None
    my_household_share_month: MoneyField | None = None
    my_personal_spending_month: MoneyField | None = None
    my_spending_ytd: MoneyField | None = None
    personal_month_history: list[PersonalMonthHistoryEntryResponse] | None = None
    budget_alerts: list[BudgetAlertResponse] | None = None
    # All scope
    total_all_spending_month: MoneyField | None = None
    total_all_spending_ytd: MoneyField | None = None

    @classmethod
    def from_result(cls, result: GetDashboardResult) -> DashboardResponse:
        cm = result.current_month
        return cls.model_validate({
            "scope": result.scope,
            "current_person_id": result.current_person_id,
            "current_month_year": cm.start_date.year,
            "current_month_month": cm.start_date.month,
            "current_month_transaction_count": cm.transaction_count,
            "upload_statuses": result.upload_statuses,
            "household_spending_month": result.household_spending_month,
            "household_spending_ytd": result.household_spending_ytd,
            "ytd_net_settlement": result.ytd_net_settlement,
            "ytd_total_settled": result.ytd_total_settled,
            "settlement_year": result.settlement_year,
            "month_history": result.month_history,
            "persons": result.persons,
            "unmapped_categories": result.unmapped_categories,
            "is_finalized": result.is_finalized,
            "finalized_at": result.finalized_at,
            "my_spending_month": result.my_spending_month,
            "my_household_share_month": result.my_household_share_month,
            "my_personal_spending_month": result.my_personal_spending_month,
            "my_spending_ytd": result.my_spending_ytd,
            "personal_month_history": result.personal_month_history,
            "budget_alerts": result.budget_alerts,
            "total_all_spending_month": result.total_all_spending_month,
            "total_all_spending_ytd": result.total_all_spending_ytd,
        })
