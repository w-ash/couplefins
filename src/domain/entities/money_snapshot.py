"""Dated snapshots of the outside plan model's figures: each area's sums and each cost
line. The app keeps only what the plan model sends; nothing here is typed in the app.

One push is one ``as_of`` for both kinds, kept whole: a later push for the same date
replaces it on read, and every date's newest push stays, for trends. A cost line has
exactly one area (rule 4) and may name the item or option it prices by ref or former ID.
Money is Decimal; a figure the plan model has not sent yet (spent, paid) is None.
"""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from attrs import define, field

from src.domain.validators import not_blank


@define(frozen=True, slots=True, kw_only=True)
class AreaSnapshot:
    id: UUID
    push_id: UUID
    as_of: date
    received_at: datetime
    area_key: str = field(validator=not_blank)
    name: str = field(validator=not_blank)
    budget: Decimal | None
    committed: Decimal | None
    forecast: Decimal | None
    spent: Decimal | None


@define(frozen=True, slots=True, kw_only=True)
class CostLineSnapshot:
    id: UUID
    push_id: UUID
    as_of: date
    received_at: datetime
    line_key: str = field(validator=not_blank)
    area_key: str = field(validator=not_blank)
    item_ref: str | None
    label: str
    low: Decimal | None
    high: Decimal | None
    basis: str | None
    committed: Decimal | None
    paid: Decimal | None
    forecast: Decimal | None
    payee: str | None
