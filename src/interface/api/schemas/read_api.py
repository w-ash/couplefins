"""Read API v1 schemas (`/api/ext/v1`, scope `finance:read`).

Part of the ext contract: within v1 a field is only ever added. Money is a
decimal string. `docs/ext-api.md` describes each shape.
"""

import datetime
from typing import Final
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.application.use_cases._shared.settlement_math import LedgerSettlementRecord
from src.application.use_cases._shared.transaction_reads import TagFilter
from src.application.use_cases.read_api import (
    LedgerRow,
    ReadLedgerYearResult,
    ReadMetaResult,
    ReadTransactionsCommand,
    ReadTransactionsResult,
)
from src.config.constants import AppConfig
from src.domain.entities.account import AccountKind
from src.domain.entities.category_group import GroupKind
from src.domain.ledger import MonthSettlementStatus
from src.domain.reconciliation import SettlementResult
from src.interface.api.schemas.types import DecimalString

API_VERSION: Final = "1"


class ReadPerson(BaseModel):
    id: UUID
    name: str


class ReadAccount(BaseModel):
    id: UUID
    name: str
    kind: AccountKind
    # None on a joint account.
    owner_person_id: UUID | None


class ReadMetaResponse(BaseModel):
    api_version: str
    app_version: str
    persons: list[ReadPerson]
    accounts: list[ReadAccount]

    @classmethod
    def from_result(cls, result: ReadMetaResult) -> ReadMetaResponse:
        return cls(
            api_version=API_VERSION,
            app_version=AppConfig.APP_VERSION,
            persons=[ReadPerson(id=p.id, name=p.name) for p in result.persons],
            accounts=[
                ReadAccount(
                    id=a.id, name=a.name, kind=a.kind, owner_person_id=a.owner_person_id
                )
                for a in result.accounts
            ],
        )


class ReadTransactionsQuery(BaseModel):
    """`from` and `to` are both included; `tag` may repeat."""

    model_config = ConfigDict(populate_by_name=True)

    from_: datetime.date = Field(alias="from")
    to: datetime.date
    account_id: UUID | None = None
    tag: list[str] | None = Field(
        default=None, description="Keep the rows that carry every one of these tags."
    )
    tag_prefix: str | None = Field(
        default=None,
        description="A tag namespace such as `line:`: keep the rows that carry "
        "a tag in it.",
    )

    def to_command(self) -> ReadTransactionsCommand:
        return ReadTransactionsCommand(
            start=self.from_,
            end=self.to,
            account_id=self.account_id,
            tag_filter=TagFilter(
                tags=tuple(self.tag) if self.tag else None, prefix=self.tag_prefix
            ),
        )


class ReadShare(BaseModel):
    person_id: UUID
    percentage: int
    # Signed as the row's amount; a row's shares sum to its amount.
    amount: DecimalString


class ReadTransaction(BaseModel):
    id: UUID
    account_id: UUID
    date: datetime.date
    amount: DecimalString
    merchant: str
    category: str
    category_group: str | None
    group_kind: GroupKind | None
    original_statement: str
    notes: str
    tags: list[str]
    # None on a joint account's row.
    payer_person_id: UUID | None
    payer_percentage: int
    shares: list[ReadShare]
    depositor_person_id: UUID | None
    household: bool
    is_settlement: bool
    is_excluded: bool
    month_finalized: bool
    import_id: UUID

    @classmethod
    def from_row(cls, row: LedgerRow) -> ReadTransaction:
        tx = row.transaction
        return cls(
            id=tx.id,
            account_id=tx.account_id,
            date=tx.date,
            amount=tx.amount,
            merchant=tx.merchant,
            category=tx.category,
            category_group=row.category_group,
            group_kind=row.group_kind,
            original_statement=tx.original_statement,
            notes=tx.notes,
            tags=list(tx.tags),
            payer_person_id=tx.payer_person_id,
            payer_percentage=tx.payer_percentage,
            shares=[
                ReadShare(
                    person_id=s.person_id, percentage=s.percentage, amount=s.amount
                )
                for s in row.shares
            ],
            depositor_person_id=tx.depositor_person_id,
            household=tx.household,
            is_settlement=tx.is_settlement,
            is_excluded=tx.is_excluded,
            month_finalized=row.month_finalized,
            import_id=tx.upload_id,
        )


class ReadTransactionsResponse(BaseModel):
    transactions: list[ReadTransaction]

    @classmethod
    def from_result(cls, result: ReadTransactionsResult) -> ReadTransactionsResponse:
        return cls(transactions=[ReadTransaction.from_row(r) for r in result.rows])


class ReadPortion(BaseModel):
    year: int
    month: int
    amount: DecimalString


class ReadSettlement(BaseModel):
    id: UUID
    amount: DecimalString
    from_person_id: UUID
    to_person_id: UUID
    method: str | None
    is_waived: bool
    notes: str
    settled_at: datetime.datetime
    created_at: datetime.datetime
    linked_transaction_ids: list[UUID]
    portions: list[ReadPortion]

    @classmethod
    def from_entry(cls, entry: LedgerSettlementRecord) -> ReadSettlement:
        s = entry.record.settlement
        return cls(
            id=s.id,
            amount=s.amount,
            from_person_id=s.from_person_id,
            to_person_id=s.to_person_id,
            method=s.method,
            is_waived=s.is_waived,
            notes=s.notes,
            settled_at=s.settled_at,
            created_at=s.created_at,
            linked_transaction_ids=entry.record.linked_transaction_ids,
            portions=[
                ReadPortion(year=p.year, month=p.month, amount=p.amount)
                for p in entry.application.portions
            ],
        )


class ReadSettlementsResponse(BaseModel):
    settlements: list[ReadSettlement]

    @classmethod
    def from_result(cls, result: ReadLedgerYearResult) -> ReadSettlementsResponse:
        return cls(
            settlements=[ReadSettlement.from_entry(s) for s in result.settlements]
        )


class ReadOwed(BaseModel):
    """`from_person_id` owes `to_person_id` `amount` (always positive)."""

    amount: DecimalString
    from_person_id: UUID
    to_person_id: UUID


def _owed(result: SettlementResult | None) -> ReadOwed | None:
    if result is None:
        return None
    return ReadOwed(
        amount=result.amount,
        from_person_id=result.from_person_id,
        to_person_id=result.to_person_id,
    )


class ReadBalanceMonth(BaseModel):
    """One month as Settle Up shows it; null means zero."""

    month: int
    charged: ReadOwed | None  # net of the month's charges' shares
    paid: ReadOwed | None  # net of the settlement portions applied to it
    balance: ReadOwed | None  # charged less paid
    status: MonthSettlementStatus


class ReadBalanceTotal(BaseModel):
    """The year: the sum of its months; null means zero."""

    charged: ReadOwed | None
    paid: ReadOwed | None
    balance: ReadOwed | None


class ReadBalancesResponse(BaseModel):
    year: int
    months: list[ReadBalanceMonth]
    total: ReadBalanceTotal

    @classmethod
    def from_result(cls, result: ReadLedgerYearResult) -> ReadBalancesResponse:
        year = result.year
        return cls(
            year=year.year,
            months=[
                ReadBalanceMonth(
                    month=m.month,
                    charged=_owed(m.charged),
                    paid=_owed(m.paid),
                    balance=_owed(m.balance),
                    status=m.status,
                )
                for m in result.months
            ],
            total=ReadBalanceTotal(
                charged=_owed(year.charged),
                paid=_owed(year.paid),
                balance=_owed(year.balance),
            ),
        )
