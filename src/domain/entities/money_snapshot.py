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

from attrs import define


@define(frozen=True, slots=True, kw_only=True)
class AreaSnapshot:
    id: UUID
    push_id: UUID
    as_of: date
    received_at: datetime
    area_key: str
    name: str
    budget: Decimal | None
    committed: Decimal | None
    forecast: Decimal | None
    spent: Decimal | None

    def __attrs_post_init__(self) -> None:
        if not self.area_key.strip() or not self.name.strip():
            raise ValueError("An area needs a key and a name")


@define(frozen=True, slots=True, kw_only=True)
class CostLineSnapshot:
    id: UUID
    push_id: UUID
    as_of: date
    received_at: datetime
    line_key: str
    area_key: str
    item_ref: str | None
    label: str
    low: Decimal | None
    high: Decimal | None
    basis: str | None
    committed: Decimal | None
    paid: Decimal | None
    forecast: Decimal | None
    payee: str | None

    def __attrs_post_init__(self) -> None:
        if not self.line_key.strip():
            raise ValueError("A cost line needs a key")
        if not self.area_key.strip():
            raise ValueError(f"Cost line {self.line_key} has no area")
