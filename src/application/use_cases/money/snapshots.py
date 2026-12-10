"""The plan model's push, and the reads that show its figures beside the work.

The push is outside the "tracker closed" switch: it holds the plan model's figures, not
tracker records. The area view reads only the snapshots and the tracker, never the
owners' share accounts or the House page's figures. Sums are computed here and served precomputed.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import cast
from uuid import UUID, uuid4

from attrs import define

from src.application.use_cases.work.reads import TrackerRead, read_tracker
from src.domain.area_trends import Band, band
from src.domain.entities.money_snapshot import AreaSnapshot, CostLineSnapshot
from src.domain.entities.work import WorkItem, parse_ref
from src.domain.exceptions import NotFoundError, ValidationError
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol


@define(frozen=True, slots=True, kw_only=True)
class AreaIn:
    area_key: str
    name: str
    budget: Decimal | None = None
    committed: Decimal | None = None
    forecast: Decimal | None = None
    spent: Decimal | None = None


@define(frozen=True, slots=True, kw_only=True)
class LineIn:
    line_key: str
    area_key: str
    label: str
    item_ref: str | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    basis: str | None = None
    committed: Decimal | None = None
    paid: Decimal | None = None
    forecast: Decimal | None = None
    payee: str | None = None


@define(frozen=True, slots=True)
class PushResult:
    as_of: date
    received_at: datetime
    areas: tuple[AreaSnapshot, ...]
    lines: tuple[CostLineSnapshot, ...]
    unmatched: tuple[str, ...]


async def _resolver(uow: UnitOfWorkProtocol) -> dict[str, UUID]:
    """Every ref (``W-n``) and former ID, to the item it names."""
    items = await uow.work_items.list_all()
    found = {f"W-{i.ref}": i.id for i in items}
    for item_id, formers in (await uow.former_ids.list_all()).items():
        for f in formers:
            found[f] = item_id
    return found


def resolve(refs: dict[str, UUID], item_ref: str | None) -> UUID | None:
    if not item_ref:
        return None
    ref = parse_ref(item_ref)
    return refs.get(f"W-{ref}") if ref is not None else refs.get(item_ref.strip())


@define(frozen=True, slots=True)
class PushSnapshotsCommand:
    as_of: date
    areas: Sequence[AreaIn]
    lines: Sequence[LineIn]


@define(slots=True)
class PushSnapshotsUseCase:
    async def execute(
        self, command: PushSnapshotsCommand, uow: UnitOfWorkProtocol
    ) -> PushResult:
        """Store one push whole. Raise ValidationError for a repeated key or a line whose
        area is missing or not among the pushed areas."""
        area_keys = [a.area_key for a in command.areas]
        if len(set(area_keys)) != len(area_keys):
            raise ValidationError("Two areas share a key")
        line_keys = [x.line_key for x in command.lines]
        if len(set(line_keys)) != len(line_keys):
            raise ValidationError("Two cost lines share a key")
        for line in command.lines:
            if not line.area_key.strip():
                raise ValidationError(f"Cost line {line.line_key} has no area")
            if line.area_key not in area_keys:
                raise ValidationError(
                    f"Cost line {line.line_key} names area {line.area_key}, which this push lacks"
                )
        push, now = uuid4(), datetime.now(UTC)
        try:
            areas = tuple(
                AreaSnapshot(id=uuid4(), push_id=push, as_of=command.as_of, received_at=now,
                             area_key=a.area_key, name=a.name, budget=a.budget,
                             committed=a.committed, forecast=a.forecast, spent=a.spent)
                for a in command.areas
            )  # fmt: skip
            lines = tuple(
                CostLineSnapshot(id=uuid4(), push_id=push, as_of=command.as_of, received_at=now,
                                 line_key=x.line_key, area_key=x.area_key, item_ref=x.item_ref,
                                 label=x.label, low=x.low, high=x.high, basis=x.basis,
                                 committed=x.committed, paid=x.paid, forecast=x.forecast,
                                 payee=x.payee)
                for x in command.lines
            )  # fmt: skip
        except ValueError as e:
            raise ValidationError(str(e)) from e
        async with uow:
            refs = await _resolver(uow)
            await uow.money_snapshots.add(list(areas), list(lines))
            await uow.commit()
        unmatched = tuple(
            x.line_key
            for x in lines
            if x.item_ref and resolve(refs, x.item_ref) is None
        )
        return PushResult(command.as_of, now, areas, lines, unmatched)


@define(frozen=True, slots=True)
class AreaLine:
    area: AreaSnapshot
    open_items: int


@define(frozen=True, slots=True)
class AreaView:
    as_of: date | None
    areas: tuple[AreaLine, ...]


async def area_view(uow: UnitOfWorkProtocol) -> AreaView:
    """Each area's figures from the newest snapshot, with its open work counted."""
    read = await read_tracker(uow)
    async with uow:
        areas, _ = await uow.money_snapshots.newest()
    open_by_area: dict[str, int] = {}
    for item in read.items.values():
        area = read.areas.get(item.id)
        if area and not item.is_closed and item.status != "proposed":
            open_by_area[area] = open_by_area.get(area, 0) + 1
    return AreaView(
        as_of=areas[0].as_of if areas else None,
        areas=tuple(AreaLine(a, open_by_area.get(a.area_key, 0)) for a in areas),
    )


@define(frozen=True, slots=True)
class LineGroup:
    """An item's (or option's) cost lines and their sums."""

    item: WorkItem
    lines: tuple[CostLineSnapshot, ...]
    low: Decimal
    high: Decimal
    committed: Decimal
    forecast: Decimal


@define(frozen=True, slots=True)
class CostLinesView:
    as_of: date | None
    groups: tuple[LineGroup, ...]
    low: Decimal
    high: Decimal
    committed: Decimal
    forecast: Decimal


def _total(lines: Sequence[CostLineSnapshot], field: str) -> Decimal:
    values = [cast(Decimal | None, getattr(x, field)) for x in lines]
    return sum((v for v in values if v is not None), Decimal(0))


def _group(item: WorkItem, lines: Sequence[CostLineSnapshot]) -> LineGroup:
    return LineGroup(item, tuple(lines), _total(lines, "low"), _total(lines, "high"),
                     _total(lines, "committed"), _total(lines, "forecast"))  # fmt: skip


async def cost_lines_for(uow: UnitOfWorkProtocol, item_id: UUID) -> CostLinesView:
    """The newest snapshot's lines for an item: a decision's per option, a project's
    per item under it, any other item's own. A line whose item is Dropped stays."""
    read: TrackerRead = await read_tracker(uow)
    item = read.items.get(item_id)
    if item is None:
        raise NotFoundError(f"Item {item_id} not found")
    async with uow:
        _, lines = await uow.money_snapshots.newest()
        refs = await _resolver(uow)
    by_item: dict[UUID, list[CostLineSnapshot]] = {}
    for line in lines:
        target = resolve(refs, line.item_ref)
        if target is not None:
            by_item.setdefault(target, []).append(line)
    if item.type == "decision":
        members = read.tracker.children(item.id)
    elif item.type == "project":
        members = [item, *read.tracker.descendants(item.id)]
    else:
        members = [item]
    groups = tuple(_group(m, by_item[m.id]) for m in members if m.id in by_item)
    every = [x for g in groups for x in g.lines]
    return CostLinesView(
        as_of=lines[0].as_of if lines else None,
        groups=groups,
        low=_total(every, "low"),
        high=_total(every, "high"),
        committed=_total(every, "committed"),
        forecast=_total(every, "forecast"),
    )


@define(frozen=True, slots=True)
class TrendPoint:
    as_of: date
    budget: Decimal | None
    committed: Decimal | None
    forecast: Decimal | None
    band: Band


@define(frozen=True, slots=True)
class AreaTrend:
    area_key: str
    name: str
    points: tuple[TrendPoint, ...]


async def area_trends(uow: UnitOfWorkProtocol) -> list[AreaTrend]:
    """Each area's figures at every snapshot date, oldest first, with its band."""
    async with uow:
        history = await uow.money_snapshots.area_history()
    by_area: dict[str, list[AreaSnapshot]] = {}
    for a in history:
        by_area.setdefault(a.area_key, []).append(a)
    return [
        AreaTrend(
            area_key=key,
            name=rows[-1].name,
            points=tuple(
                TrendPoint(
                    r.as_of,
                    r.budget,
                    r.committed,
                    r.forecast,
                    band(r.budget, r.forecast),
                )
                for r in rows
            ),
        )
        for key, rows in sorted(by_area.items())
    ]
