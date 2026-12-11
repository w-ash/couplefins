from datetime import datetime
from decimal import Decimal
from uuid import UUID

from src.domain.entities.co_owned_asset import (
    CONTRIBUTION_KINDS,
    CoOwnedAsset,
    ordered_kinds,
)
from src.domain.literals import parse_literal
from src.infrastructure.persistence.models.co_owned_asset_model import (
    CoOwnedAssetModel,
)
from src.infrastructure.persistence.repositories.base import (
    BaseRepository,
    optional_date,
    optional_decimal,
    optional_iso,
    optional_str,
)


class CoOwnedAssetRepository(BaseRepository[CoOwnedAsset, CoOwnedAssetModel]):
    _model_class = CoOwnedAssetModel

    @staticmethod
    def _to_domain(model: CoOwnedAssetModel) -> CoOwnedAsset:
        return CoOwnedAsset(
            id=UUID(model.id),
            name=model.name,
            repair_threshold=Decimal(model.repair_threshold),
            qualifying_kinds=frozenset(
                parse_literal(kind, CONTRIBUTION_KINDS, "contribution kind")
                for kind in model.qualifying_kinds
            ),
            bank_balance=optional_decimal(model.bank_balance),
            bank_balance_as_of=optional_date(model.bank_balance_as_of),
            created_at=datetime.fromisoformat(model.created_at),
        )

    @staticmethod
    def _to_model(entity: CoOwnedAsset) -> CoOwnedAssetModel:
        return CoOwnedAssetModel(
            id=str(entity.id),
            name=entity.name,
            repair_threshold=str(entity.repair_threshold),
            # In CONTRIBUTION_KINDS order, so a save writes the same list
            # for the same set.
            qualifying_kinds=ordered_kinds(entity.qualifying_kinds),
            bank_balance=optional_str(entity.bank_balance),
            bank_balance_as_of=optional_iso(entity.bank_balance_as_of),
            created_at=entity.created_at.isoformat(),
        )

    async def get_current(self) -> CoOwnedAsset | None:
        """The couple's asset: the oldest, as there is one per couple."""
        return await self._first(self._select().order_by(CoOwnedAssetModel.created_at))
