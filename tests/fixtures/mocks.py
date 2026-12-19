from collections.abc import Awaitable, Callable, Collection, Sequence
from datetime import datetime
from typing import cast
from unittest.mock import AsyncMock
from uuid import UUID

from src.application.use_cases.auth import Passwords
from src.domain.entities.category import Category
from src.domain.entities.category_group import CategoryGroup
from src.domain.entities.home import (
    Blocker,
    Change,
    Item,
    ItemDate,
    ItemPlace,
    Party,
    Phase,
    Place,
)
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
    _mock_change_log(uow.changes)
    return uow


def make_home_uow(
    persons: Sequence[Person],
    now: datetime,
    *,
    items: Sequence[Item] = (),
    changes: Sequence[Change] = (),
    dates: Sequence[ItemDate] = (),
    blockers: Sequence[Blocker] = (),
    phases: Sequence[Phase] = (),
    parties: Sequence[Party] = (),
    places: Sequence[Place] = (),
    item_places: Sequence[ItemPlace] = (),
) -> AsyncMock:
    """A unit of work holding one home, as ``read_home`` reads it: each item last
    changed at ``now``, and no captures."""
    uow = make_mock_uow(persons=persons)
    uow.items.list_all.return_value = list(items)
    uow.item_dates.list_all.return_value = list(dates)
    uow.phases.list_all.return_value = list(phases)
    uow.parties.list_all.return_value = list(parties)
    uow.places.list_all.return_value = list(places)
    uow.captures.list_all.return_value = []
    uow.item_blockers.list_active.return_value = list(blockers)
    uow.item_places.list_active.return_value = list(item_places)
    uow.item_former_ids.list_all.return_value = {}
    uow.changes.list_all.return_value = list(changes)
    uow.changes.last_change_times.return_value = {i.id: now for i in items}
    return uow


def _mock_change_log(changes: AsyncMock) -> None:
    """The change log's narrow reads, run as the SQL runs them over the log a test sets
    as ``changes.list_all.return_value`` (empty until set): in time order, then the
    order given."""
    changes.list_all.return_value = []

    def log() -> list[Change]:
        found = cast(object, changes.list_all.return_value)
        if not isinstance(found, Sequence):
            raise TypeError(f"The mock change log is a {type(found).__name__}")
        return sorted(cast(Sequence[Change], found), key=lambda c: c.at)

    def newest_applied(fields: Collection[str]) -> list[Change]:
        merges = {
            c.at
            for c in log()
            if c.record_kind == "party" and c.field == "merged_into_id"
        }
        newest = {
            (c.record_id, c.field): c
            for c in log()
            if c.field in fields and c.state == "applied" and c.at not in merges
        }
        return [c for c in log() if newest.get((c.record_id, c.field)) is c]

    def list_applied(record_ids: list[UUID], field: str) -> list[Change]:
        return [
            c
            for c in log()
            if c.record_id in record_ids and c.field == field and c.state == "applied"
        ]

    def list_since(at: datetime, actor_kind: str | None = None) -> list[Change]:
        return [c for c in log() if c.at >= at and actor_kind in {None, c.actor_kind}]

    changes.list_by_state.side_effect = lambda state: [
        c for c in reversed(log()) if c.state == state
    ]
    changes.list_by_actor.side_effect = lambda kind: [
        c for c in reversed(log()) if c.actor_kind == kind
    ]
    changes.newest_applied.side_effect = newest_applied
    changes.list_applied.side_effect = list_applied
    changes.list_since.side_effect = list_since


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
