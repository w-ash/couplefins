from typing import Protocol, Self

from src.domain.repositories.account_repository import AccountRepositoryProtocol
from src.domain.repositories.category_group_budget_repository import (
    CategoryGroupBudgetRepositoryProtocol,
)
from src.domain.repositories.category_group_repository import (
    CategoryGroupRepositoryProtocol,
)
from src.domain.repositories.category_repository import (
    CategoryRepositoryProtocol,
)
from src.domain.repositories.co_owned_asset_repository import (
    CoOwnedAssetRepositoryProtocol,
)
from src.domain.repositories.loan_repository import LoanRepositoryProtocol
from src.domain.repositories.money_snapshot_repository import (
    MoneySnapshotRepositoryProtocol,
)
from src.domain.repositories.obligation_repository import (
    ObligationRepositoryProtocol,
)
from src.domain.repositories.person_repository import PersonRepositoryProtocol
from src.domain.repositories.reconciliation_period_repository import (
    ReconciliationPeriodRepositoryProtocol,
)
from src.domain.repositories.service_token_repository import (
    ServiceTokenRepositoryProtocol,
)
from src.domain.repositories.settlement_merchant_repository import (
    SettlementMerchantRepositoryProtocol,
)
from src.domain.repositories.settlement_portion_repository import (
    SettlementPortionRepositoryProtocol,
)
from src.domain.repositories.settlement_repository import (
    SettlementRepositoryProtocol,
)
from src.domain.repositories.settlement_transaction_link_repository import (
    SettlementTransactionLinkRepositoryProtocol,
)
from src.domain.repositories.tracker_repository import (
    CaptureRepositoryProtocol,
    FormerIdRepositoryProtocol,
    ItemDateRepositoryProtocol,
    ItemPlaceRepositoryProtocol,
    NoticeEventRepositoryProtocol,
    PartyRepositoryProtocol,
    PlaceRepositoryProtocol,
    PriorityListRepositoryProtocol,
    TrackerChangeRepositoryProtocol,
    TrackerImportRepositoryProtocol,
    WorkItemRepositoryProtocol,
    WorkLinkRepositoryProtocol,
)
from src.domain.repositories.transaction_edit_repository import (
    TransactionEditRepositoryProtocol,
)
from src.domain.repositories.transaction_repository import TransactionRepositoryProtocol
from src.domain.repositories.upload_repository import UploadRepositoryProtocol


class UnitOfWorkProtocol(Protocol):  # ruff: ignore[too-many-public-methods] (one per repository)
    @property
    def persons(self) -> PersonRepositoryProtocol: ...

    @property
    def accounts(self) -> AccountRepositoryProtocol: ...

    @property
    def transactions(self) -> TransactionRepositoryProtocol: ...

    @property
    def transaction_edits(self) -> TransactionEditRepositoryProtocol: ...

    @property
    def uploads(self) -> UploadRepositoryProtocol: ...

    @property
    def category_groups(self) -> CategoryGroupRepositoryProtocol: ...

    @property
    def categories(self) -> CategoryRepositoryProtocol: ...

    @property
    def category_group_budgets(self) -> CategoryGroupBudgetRepositoryProtocol: ...

    @property
    def reconciliation_periods(self) -> ReconciliationPeriodRepositoryProtocol: ...

    @property
    def settlement_merchants(self) -> SettlementMerchantRepositoryProtocol: ...

    @property
    def settlements(self) -> SettlementRepositoryProtocol: ...

    @property
    def settlement_transaction_links(
        self,
    ) -> SettlementTransactionLinkRepositoryProtocol: ...

    @property
    def settlement_portions(self) -> SettlementPortionRepositoryProtocol: ...

    @property
    def co_owned_assets(self) -> CoOwnedAssetRepositoryProtocol: ...

    @property
    def loans(self) -> LoanRepositoryProtocol: ...

    @property
    def obligations(self) -> ObligationRepositoryProtocol: ...

    @property
    def service_tokens(self) -> ServiceTokenRepositoryProtocol: ...

    @property
    def money_snapshots(self) -> MoneySnapshotRepositoryProtocol: ...

    @property
    def captures(self) -> CaptureRepositoryProtocol: ...

    @property
    def notice_events(self) -> NoticeEventRepositoryProtocol: ...

    @property
    def work_items(self) -> WorkItemRepositoryProtocol: ...

    @property
    def work_dates(self) -> ItemDateRepositoryProtocol: ...

    @property
    def work_links(self) -> WorkLinkRepositoryProtocol: ...

    @property
    def work_item_places(self) -> ItemPlaceRepositoryProtocol: ...

    @property
    def former_ids(self) -> FormerIdRepositoryProtocol: ...

    @property
    def parties(self) -> PartyRepositoryProtocol: ...

    @property
    def places(self) -> PlaceRepositoryProtocol: ...

    @property
    def priority_lists(self) -> PriorityListRepositoryProtocol: ...

    @property
    def tracker_changes(self) -> TrackerChangeRepositoryProtocol: ...

    @property
    def tracker_imports(self) -> TrackerImportRepositoryProtocol: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: object,
    ) -> None: ...

    async def commit(self) -> None: ...

    async def rollback(self) -> None: ...
