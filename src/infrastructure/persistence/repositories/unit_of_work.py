from typing import Self

from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.events.tracker_version import tracker_version
from src.infrastructure.persistence.repositories.account_repository import (
    AccountRepository,
)
from src.infrastructure.persistence.repositories.category_group_budget_repository import (
    CategoryGroupBudgetRepository,
)
from src.infrastructure.persistence.repositories.category_group_repository import (
    CategoryGroupRepository,
)
from src.infrastructure.persistence.repositories.category_repository import (
    CategoryRepository,
)
from src.infrastructure.persistence.repositories.co_owned_asset_repository import (
    CoOwnedAssetRepository,
)
from src.infrastructure.persistence.repositories.loan_repository import (
    LoanRepository,
)
from src.infrastructure.persistence.repositories.money_snapshot_repository import (
    MoneySnapshotRepository,
)
from src.infrastructure.persistence.repositories.obligation_repository import (
    ObligationRepository,
)
from src.infrastructure.persistence.repositories.person_repository import (
    PersonRepository,
)
from src.infrastructure.persistence.repositories.reconciliation_period_repository import (
    ReconciliationPeriodRepository,
)
from src.infrastructure.persistence.repositories.service_token_repository import (
    ServiceTokenRepository,
)
from src.infrastructure.persistence.repositories.settlement_merchant_repository import (
    SettlementMerchantRepository,
)
from src.infrastructure.persistence.repositories.settlement_portion_repository import (
    SettlementPortionRepository,
)
from src.infrastructure.persistence.repositories.settlement_repository import (
    SettlementRepository,
)
from src.infrastructure.persistence.repositories.settlement_transaction_link_repository import (
    SettlementTransactionLinkRepository,
)
from src.infrastructure.persistence.repositories.tracker_repository import (
    CaptureRepository,
    FormerIdRepository,
    ItemDateRepository,
    ItemPlaceRepository,
    NoticeEventRepository,
    PartyRepository,
    PhaseRepository,
    PlaceRepository,
    PriorityListRepository,
    TrackerChangeRepository,
    TrackerImportRepository,
    WorkItemRepository,
    WorkLinkRepository,
)
from src.infrastructure.persistence.repositories.transaction_edit_repository import (
    TransactionEditRepository,
)
from src.infrastructure.persistence.repositories.transaction_repository import (
    TransactionRepository,
)
from src.infrastructure.persistence.repositories.upload_repository import (
    UploadRepository,
)


class UnitOfWork:
    """One transaction. A dry run's commit only flushes, and it ends rolled back: every
    check and write runs, and nothing is kept."""

    def __init__(self, session: AsyncSession, *, dry_run: bool = False) -> None:
        self._session = session
        self._dry_run = dry_run
        self.persons = PersonRepository(session)
        self.accounts = AccountRepository(session)
        self.transactions = TransactionRepository(session)
        self.transaction_edits = TransactionEditRepository(session)
        self.uploads = UploadRepository(session)
        self.category_groups = CategoryGroupRepository(session)
        self.categories = CategoryRepository(session)
        self.category_group_budgets = CategoryGroupBudgetRepository(session)
        self.reconciliation_periods = ReconciliationPeriodRepository(session)
        self.settlement_merchants = SettlementMerchantRepository(session)
        self.settlements = SettlementRepository(session)
        self.settlement_transaction_links = SettlementTransactionLinkRepository(session)
        self.settlement_portions = SettlementPortionRepository(session)
        self.co_owned_assets = CoOwnedAssetRepository(session)
        self.loans = LoanRepository(session)
        self.obligations = ObligationRepository(session)
        self.service_tokens = ServiceTokenRepository(session)
        self.money_snapshots = MoneySnapshotRepository(session)
        self.captures = CaptureRepository(session)
        self.notice_events = NoticeEventRepository(session)
        self.work_items = WorkItemRepository(session)
        self.work_dates = ItemDateRepository(session)
        self.work_links = WorkLinkRepository(session)
        self.work_item_places = ItemPlaceRepository(session)
        self.former_ids = FormerIdRepository(session)
        self.parties = PartyRepository(session)
        self.places = PlaceRepository(session)
        self.phases = PhaseRepository(session)
        self.priority_lists = PriorityListRepository(session)
        self.tracker_changes = TrackerChangeRepository(session)
        self.tracker_imports = TrackerImportRepository(session)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        _exc_val: BaseException | None,
        _exc_tb: object,
    ) -> None:
        if exc_type is not None or self._dry_run:
            await self.rollback()

    async def commit(self) -> None:
        if self._dry_run:
            await self._session.flush()
            return
        await self._session.commit()
        if self.tracker_changes.wrote:
            # After the commit, so a version never names a change an export cannot see.
            self.tracker_changes.wrote = False
            tracker_version.set(await self.tracker_changes.newest_id())

    async def rollback(self) -> None:
        await self._session.rollback()
