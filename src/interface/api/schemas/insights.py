from uuid import UUID

from src.application.use_cases.insights import GetSpendingTrendsResult
from src.domain.spending_lens import FlowSourceKind
from src.interface.api.schemas.persons import PersonName
from src.interface.api.schemas.reconciliation import UploadStatusResponse
from src.interface.api.schemas.types import MoneyField, Response


class MonthlyGroupSpendingItem(Response):
    year: int
    month: int
    group_id: UUID | None
    group_name: str
    amount: MoneyField


class MonthlyTotalItem(Response):
    year: int
    month: int
    total_amount: MoneyField


class GroupSummaryItem(Response):
    group_id: UUID | None
    group_name: str
    ytd_total: MoneyField
    transaction_count: int


class GroupComparisonItem(Response):
    group_id: UUID | None
    group_name: str
    current_month_amount: MoneyField
    trailing_average: MoneyField
    delta_amount: MoneyField
    delta_percentage: MoneyField
    is_new: bool


class CategoryComparisonItem(Response):
    category: str
    group_id: UUID | None
    group_name: str
    current_month_amount: MoneyField
    trailing_average: MoneyField
    delta_amount: MoneyField
    delta_percentage: MoneyField
    is_new: bool


class SpendingFlowCellItem(Response):
    source_kind: FlowSourceKind
    source_person_id: UUID | None
    group_id: UUID | None
    group_name: str
    category: str
    amount: MoneyField
    transaction_count: int


class TopMerchantItem(Response):
    merchant: str
    amount: MoneyField
    transaction_count: int
    category: str
    group_id: UUID | None


class SpendingFlowItem(Response):
    cells: list[SpendingFlowCellItem]
    top_merchants: list[TopMerchantItem]


class SpendingTrendsResponse(Response):
    year: int
    month: int
    monthly_group_spending: list[MonthlyGroupSpendingItem]
    monthly_totals: list[MonthlyTotalItem]
    group_summaries: list[GroupSummaryItem]
    comparison_cards: list[GroupComparisonItem]
    category_comparisons: list[CategoryComparisonItem]
    month_flow: SpendingFlowItem
    ytd_flow: SpendingFlowItem
    persons: list[PersonName]
    upload_statuses: list[UploadStatusResponse]
    comparison_monthly_group_spending: list[MonthlyGroupSpendingItem]

    @classmethod
    def from_result(cls, result: GetSpendingTrendsResult) -> SpendingTrendsResponse:
        return cls.model_validate({
            "year": result.year,
            "month": result.month,
            "monthly_group_spending": result.trends.monthly_group_spending,
            "monthly_totals": result.trends.monthly_totals,
            "group_summaries": result.trends.group_summaries,
            "comparison_cards": result.comparison_cards,
            "category_comparisons": result.category_comparisons,
            "month_flow": result.month_flow,
            "ytd_flow": result.ytd_flow,
            "persons": result.persons,
            "upload_statuses": result.upload_statuses,
            "comparison_monthly_group_spending": (
                result.comparison_monthly_group_spending
            ),
        })
