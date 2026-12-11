from unittest.mock import AsyncMock

from src.domain.repositories.unit_of_work import (
    AccountRepositoryProtocol,
    CategoryGroupBudgetRepositoryProtocol,
    CategoryGroupRepositoryProtocol,
    CategoryRepositoryProtocol,
    CoOwnedAssetRepositoryProtocol,
    LoanRepositoryProtocol,
    ObligationRepositoryProtocol,
    PersonRepositoryProtocol,
    ReconciliationPeriodRepositoryProtocol,
    SettlementMerchantRepositoryProtocol,
    SettlementPortionRepositoryProtocol,
    SettlementRepositoryProtocol,
    SettlementTransactionLinkRepositoryProtocol,
    TransactionEditRepositoryProtocol,
    TransactionRepositoryProtocol,
    UnitOfWorkProtocol,
    UploadRepositoryProtocol,
)


def make_mock_uow() -> AsyncMock:
    uow = AsyncMock(spec=UnitOfWorkProtocol)
    uow.persons = AsyncMock(spec=PersonRepositoryProtocol)
    uow.accounts = AsyncMock(spec=AccountRepositoryProtocol)
    uow.transactions = AsyncMock(spec=TransactionRepositoryProtocol)
    uow.transaction_edits = AsyncMock(spec=TransactionEditRepositoryProtocol)
    uow.uploads = AsyncMock(spec=UploadRepositoryProtocol)
    uow.category_groups = AsyncMock(spec=CategoryGroupRepositoryProtocol)
    uow.categories = AsyncMock(spec=CategoryRepositoryProtocol)
    uow.category_group_budgets = AsyncMock(spec=CategoryGroupBudgetRepositoryProtocol)
    uow.reconciliation_periods = AsyncMock(spec=ReconciliationPeriodRepositoryProtocol)
    uow.settlement_merchants = AsyncMock(spec=SettlementMerchantRepositoryProtocol)
    uow.settlement_merchants.get_all.return_value = []
    uow.settlement_merchants.count.return_value = 0
    uow.settlements = AsyncMock(spec=SettlementRepositoryProtocol)
    uow.settlement_transaction_links = AsyncMock(
        spec=SettlementTransactionLinkRepositoryProtocol
    )
    uow.settlement_transaction_links.get_by_transaction_id.return_value = []
    uow.settlement_transaction_links.get_by_transaction_ids.return_value = []
    uow.reconciliation_periods.get_by_period.return_value = None
    uow.reconciliation_periods.get_by_periods.return_value = []
    uow.reconciliation_periods.get_by_year.return_value = []
    uow.settlements.get_all.return_value = []
    uow.persons.get_all.return_value = []
    uow.categories.get_all.return_value = []
    uow.category_groups.get_all.return_value = []
    uow.settlement_portions = AsyncMock(spec=SettlementPortionRepositoryProtocol)
    uow.settlement_portions.get_all.return_value = []
    uow.transactions.get_settlement_relevant_by_date_range.return_value = []
    uow.transactions.get_all_settlement_relevant.return_value = []
    uow.transactions.get_by_account_ids_and_original_date_range.return_value = []
    uow.transactions.get_by_account_ids.return_value = []
    uow.uploads.get_by_ids.return_value = []
    uow.accounts.get_all.return_value = []
    uow.accounts.get_by_ids.return_value = []
    uow.transactions.get_latest_household_transaction_date.return_value = None
    uow.transactions.get_by_tag_prefixes.return_value = []
    uow.co_owned_assets = AsyncMock(spec=CoOwnedAssetRepositoryProtocol)
    uow.co_owned_assets.get_current.return_value = None
    uow.loans = _mock_loans()
    uow.obligations = _mock_obligations()
    return uow


def _mock_loans() -> AsyncMock:
    loans = AsyncMock(spec=LoanRepositoryProtocol)
    loans.get_by_id.return_value = None
    loans.get_by_slug.return_value = None
    loans.get_by_asset_id.return_value = []
    loans.exists_replaced_by.return_value = False
    loans.save = AsyncMock(side_effect=lambda entity: entity)
    return loans


def _mock_obligations() -> AsyncMock:
    obligations = AsyncMock(spec=ObligationRepositoryProtocol)
    obligations.get_by_id.return_value = None
    obligations.get_by_asset_id.return_value = []
    obligations.get_by_loan_id.return_value = []
    obligations.get_by_paid_transaction_ids.return_value = []
    obligations.save = AsyncMock(side_effect=lambda entity: entity)
    obligations.save_batch = AsyncMock(side_effect=lambda entities: entities)
    obligations.delete_by_ids.return_value = 0
    return obligations


def set_passthrough_save(uow_mock: AsyncMock) -> None:
    """Configure settlements.save to return the entity as-is."""
    uow_mock.settlements.save = AsyncMock(side_effect=lambda entity: entity)
