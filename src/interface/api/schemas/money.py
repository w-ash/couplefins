"""The plan model's push (``/api/ext/v1/money/snapshots``) and the views that show its
figures beside the work, each labeled with the snapshot's date. Money is a decimal string."""

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from src.application.use_cases.money.snapshots import (
    AreaIn,
    AreaTrend,
    AreaView,
    CostLinesView,
    LineIn,
    PushResult,
)
from src.domain.area_trends import Band
from src.domain.entities.money_snapshot import AreaSnapshot, CostLineSnapshot

type Money = Decimal | None


class AreaSnapshotIn(BaseModel):
    area_key: str = Field(min_length=1)
    name: str = Field(min_length=1)
    budget: Money = None
    committed: Money = None
    forecast: Money = None
    spent: Money = None


class CostLineIn(BaseModel):
    line_key: str = Field(min_length=1)
    # Exactly one area (rule 4): a string, never a list.
    area_key: str
    label: str = Field(min_length=1)
    item_ref: str | None = None
    low: Money = None
    high: Money = None
    basis: str | None = None
    committed: Money = None
    paid: Money = None
    forecast: Money = None
    payee: str | None = None


class SnapshotPushRequest(BaseModel):
    as_of: date
    areas: list[AreaSnapshotIn]
    lines: list[CostLineIn] = []

    def area_inputs(self) -> list[AreaIn]:
        return [
            AreaIn(
                area_key=a.area_key,
                name=a.name,
                budget=a.budget,
                committed=a.committed,
                forecast=a.forecast,
                spent=a.spent,
            )
            for a in self.areas
        ]

    def line_inputs(self) -> list[LineIn]:
        return [
            LineIn(
                line_key=x.line_key,
                area_key=x.area_key,
                label=x.label,
                item_ref=x.item_ref,
                low=x.low,
                high=x.high,
                basis=x.basis,
                committed=x.committed,
                paid=x.paid,
                forecast=x.forecast,
                payee=x.payee,
            )
            for x in self.lines
        ]


class AreaSnapshotOut(BaseModel):
    area_key: str
    name: str
    budget: Money
    committed: Money
    forecast: Money
    spent: Money

    @classmethod
    def from_domain(cls, a: AreaSnapshot) -> AreaSnapshotOut:
        return cls(
            area_key=a.area_key,
            name=a.name,
            budget=a.budget,
            committed=a.committed,
            forecast=a.forecast,
            spent=a.spent,
        )


class CostLineOut(BaseModel):
    line_key: str
    area_key: str
    item_ref: str | None
    label: str
    low: Money
    high: Money
    basis: str | None
    committed: Money
    paid: Money
    forecast: Money
    payee: str | None

    @classmethod
    def from_domain(cls, x: CostLineSnapshot) -> CostLineOut:
        return cls(
            line_key=x.line_key,
            area_key=x.area_key,
            item_ref=x.item_ref,
            label=x.label,
            low=x.low,
            high=x.high,
            basis=x.basis,
            committed=x.committed,
            paid=x.paid,
            forecast=x.forecast,
            payee=x.payee,
        )


class SnapshotPushResponse(BaseModel):
    """The stored push, and the keys of lines whose item_ref names no item (yet)."""

    as_of: date
    received_at: datetime
    areas: list[AreaSnapshotOut]
    lines: list[CostLineOut]
    unmatched: list[str]

    @classmethod
    def from_domain(cls, r: PushResult) -> SnapshotPushResponse:
        return cls(
            as_of=r.as_of,
            received_at=r.received_at,
            areas=[AreaSnapshotOut.from_domain(a) for a in r.areas],
            lines=[CostLineOut.from_domain(x) for x in r.lines],
            unmatched=list(r.unmatched),
        )


class AreaLineResponse(BaseModel):
    area_key: str
    name: str
    budget: Money
    committed: Money
    forecast: Money
    spent: Money
    open_items: int


class AreaViewResponse(BaseModel):
    """``as_of`` labels every figure: "from the plan model, as of <date>"."""

    as_of: date | None
    areas: list[AreaLineResponse]

    @classmethod
    def from_domain(cls, view: AreaView) -> AreaViewResponse:
        return cls(
            as_of=view.as_of,
            areas=[
                AreaLineResponse(
                    area_key=x.area.area_key,
                    name=x.area.name,
                    budget=x.area.budget,
                    committed=x.area.committed,
                    forecast=x.area.forecast,
                    spent=x.area.spent,
                    open_items=x.open_items,
                )
                for x in view.areas
            ],
        )


class LineGroupResponse(BaseModel):
    item_id: UUID
    title: str
    status: str
    dropped: bool
    lines: list[CostLineOut]
    low: Decimal
    high: Decimal
    committed: Decimal
    forecast: Decimal


class CostLinesResponse(BaseModel):
    as_of: date | None
    groups: list[LineGroupResponse]
    low: Decimal
    high: Decimal
    committed: Decimal
    forecast: Decimal

    @classmethod
    def from_domain(cls, view: CostLinesView) -> CostLinesResponse:
        return cls(
            as_of=view.as_of,
            groups=[
                LineGroupResponse(
                    item_id=g.item.id,
                    title=g.item.title,
                    status=g.item.status,
                    dropped=g.item.status == "dropped",
                    lines=[CostLineOut.from_domain(x) for x in g.lines],
                    low=g.low,
                    high=g.high,
                    committed=g.committed,
                    forecast=g.forecast,
                )
                for g in view.groups
            ],
            low=view.low,
            high=view.high,
            committed=view.committed,
            forecast=view.forecast,
        )


class TrendPointResponse(BaseModel):
    as_of: date
    budget: Money
    committed: Money
    forecast: Money
    band: Band


class AreaTrendResponse(BaseModel):
    area_key: str
    name: str
    points: list[TrendPointResponse]

    @classmethod
    def from_domain(cls, trend: AreaTrend) -> AreaTrendResponse:
        return cls(
            area_key=trend.area_key,
            name=trend.name,
            points=[
                TrendPointResponse(
                    as_of=p.as_of,
                    budget=p.budget,
                    committed=p.committed,
                    forecast=p.forecast,
                    band=p.band,
                )
                for p in trend.points
            ],
        )
