"""Erase home items: the one place a home record is deleted.

An item an owner says never should have been there goes with every trace: its dates,
blockers, places, former IDs, and the changes to them, and each blocker by which it
blocked an item that stays, with that blocker's changes. A capture filed onto it goes
back to its person's open captures, and its filing change goes.
"""

from collections.abc import Collection
from uuid import UUID

from sqlalchemy import and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.home import format_ref
from src.infrastructure.persistence.models.home_models import (
    CaptureModel,
    ChangeModel,
    ItemBlockerModel,
    ItemDateModel,
    ItemFormerIdModel,
    ItemModel,
    ItemPlaceModel,
)
from src.infrastructure.persistence.repositories.base import id_strs


async def erase_items(session: AsyncSession, ids: Collection[UUID]) -> None:
    """Delete the items and every row that names them. Their changes go after the
    blockers and places that name changes, and the items last."""
    gone = id_strs(ids)
    refs = [
        format_ref(r)
        for r in (
            await session.execute(select(ItemModel.ref).where(ItemModel.id.in_(gone)))
        ).scalars()
    ]
    await session.execute(
        update(CaptureModel)
        .where(CaptureModel.filed_item_id.in_(gone))
        .values(filed_item_id=None)
    )
    for model, column in (
        (ItemDateModel, ItemDateModel.item_id),
        (ItemPlaceModel, ItemPlaceModel.item_id),
        (ItemFormerIdModel, ItemFormerIdModel.item_id),
        (ItemBlockerModel, ItemBlockerModel.item_id),
        (ItemBlockerModel, ItemBlockerModel.blocker_id),
    ):
        await session.execute(delete(model).where(column.in_(gone)))
    await session.execute(
        delete(ChangeModel).where(
            or_(
                ChangeModel.record_id.in_(gone),
                and_(
                    ChangeModel.record_kind == "blocker",
                    or_(
                        ChangeModel.old_value.in_(refs), ChangeModel.new_value.in_(refs)
                    ),
                ),
                and_(
                    ChangeModel.record_kind == "capture",
                    ChangeModel.field == "filed_item_id",
                    or_(
                        ChangeModel.old_value.in_(gone), ChangeModel.new_value.in_(gone)
                    ),
                ),
            )
        )
    )
    await session.execute(delete(ItemModel).where(ItemModel.id.in_(gone)))
    await session.flush()
