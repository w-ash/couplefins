from collections.abc import Awaitable, Callable, Sequence
from unittest.mock import AsyncMock

from src.application.use_cases.auth import Passwords
from src.domain.entities.category import Category
from src.domain.entities.category_group import CategoryGroup
from src.domain.entities.person import Person
from src.domain.entities.settlement import Settlement
from src.domain.entities.settlement_portion import SettlementPortion
from src.domain.entities.transaction import Transaction
from src.domain.reconciliation import filter_split_transactions
from src.domain.repositories.unit_of_work import (
    LoanRepositoryProtocol,
    ObligationRepositoryProtocol,
    UnitOfWorkProtocol,
)


def _repository_specs() -> dict[str, type]:
    """Each repository property of the unit of work, with its protocol."""
    return {
        name: member.fget.__annotations__["return"]
        for name, member in vars(UnitOfWorkProtocol).items()
        if isinstance(member, property) and member.fget
    }


def make_mock_uow(
    *,
    persons: Sequence[Person] = (),
    transactions: Sequence[Transaction] = (),
    settlements: Sequence[Settlement] = (),
    portions: Sequence[SettlementPortion] = (),
    groups: Sequence[CategoryGroup] = (),
    categories: Sequence[Category] = (),
) -> AsyncMock:
    """A unit of work whose repositories are spec'd mocks with empty reads.

    The keyword datasets wire every fetch of that entity. `transactions`
    mirrors the SQL filters: household rows for spending, split-relevant rows
    for balances.
    """
    uow = AsyncMock(spec=UnitOfWorkProtocol)
    for name, protocol in _repository_specs().items():
        setattr(uow, name, AsyncMock(spec=protocol))
    uow.persons.get_all.return_value = list(persons)
    uow.persons.get_by_ids.return_value = list(persons)
    uow.categories.get_all.return_value = list(categories)
    uow.category_groups.get_all.return_value = list(groups)
    uow.settlements.get_all.return_value = list(settlements)
    uow.settlement_portions.get_all.return_value = list(portions)
    split = filter_split_transactions(list(transactions))
    uow.transactions.get_household_by_year.return_value = [
        tx for tx in transactions if tx.household and not tx.is_settlement
    ]
    uow.transactions.get_settlement_relevant_by_date_range.return_value = split
    uow.transactions.get_all_settlement_relevant.return_value = split
    uow.transactions.get_by_account_ids_and_original_date_range.return_value = []
    uow.transactions.get_by_account_ids.return_value = []
    uow.transactions.get_latest_household_transaction_date.return_value = None
    uow.transactions.get_by_tag_prefixes.return_value = []
    uow.uploads.get_by_ids.return_value = []
    uow.uploads.get_by_person_ids_with_transactions_in_date_range.return_value = []
    uow.accounts.get_all.return_value = []
    uow.accounts.get_by_ids.return_value = []
    uow.settlement_merchants.get_all.return_value = []
    uow.settlement_merchants.count.return_value = 0
    uow.settlement_transaction_links.get_by_transaction_id.return_value = []
    uow.settlement_transaction_links.get_by_transaction_ids.return_value = []
    uow.reconciliation_periods.get_by_period.return_value = None
    uow.reconciliation_periods.get_by_periods.return_value = []
    uow.reconciliation_periods.get_by_year.return_value = []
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


def run_on(uow: object) -> Callable[..., Awaitable[object]]:
    """A stand-in for `execute_use_case` that runs each use case on `uow`."""

    async def run(
        use_case: Callable[..., Awaitable[object]], /, *args: object, **kwargs: object
    ) -> object:
        return await use_case(uow, *args, **kwargs)

    return run


def fake_passwords(*, verify_result: bool = True) -> Passwords:
    """Password functions that hash to ``hashed:<plain>`` and verify as told."""

    async def verify(_plain: str, _hashed: str) -> bool:
        return verify_result

    async def hash_(plain: str) -> str:
        return f"hashed:{plain}"

    return Passwords(verify=verify, hash=hash_)
