from uuid import UUID

from src.domain.entities.settlement_transaction_link import SettlementTransactionLink
from src.infrastructure.persistence.models.settlement_transaction_link_model import (
    SettlementTransactionLinkModel,
)
from src.infrastructure.persistence.repositories.base import BaseRepository, id_strs


class SettlementTransactionLinkRepository(
    BaseRepository[SettlementTransactionLink, SettlementTransactionLinkModel]
):
    _model_class = SettlementTransactionLinkModel

    @staticmethod
    def _to_domain(model: SettlementTransactionLinkModel) -> SettlementTransactionLink:
        return SettlementTransactionLink(
            id=UUID(model.id),
            settlement_id=UUID(model.settlement_id),
            transaction_id=UUID(model.transaction_id),
        )

    @staticmethod
    def _to_model(entity: SettlementTransactionLink) -> SettlementTransactionLinkModel:
        return SettlementTransactionLinkModel(
            id=str(entity.id),
            settlement_id=str(entity.settlement_id),
            transaction_id=str(entity.transaction_id),
        )

    async def get_by_settlement_ids(
        self, settlement_ids: list[UUID]
    ) -> list[SettlementTransactionLink]:
        if not settlement_ids:
            return []
        return await self._where(
            SettlementTransactionLinkModel.settlement_id.in_(id_strs(settlement_ids))
        )

    async def get_by_transaction_id(
        self, transaction_id: UUID
    ) -> list[SettlementTransactionLink]:
        return await self._where(
            SettlementTransactionLinkModel.transaction_id == str(transaction_id)
        )

    async def get_by_transaction_ids(
        self, transaction_ids: list[UUID]
    ) -> list[SettlementTransactionLink]:
        if not transaction_ids:
            return []
        return await self._where(
            SettlementTransactionLinkModel.transaction_id.in_(id_strs(transaction_ids))
        )

    async def delete_by_transaction_ids(self, transaction_ids: list[UUID]) -> int:
        if not transaction_ids:
            return 0
        return await self._delete_where(
            SettlementTransactionLinkModel.transaction_id.in_(id_strs(transaction_ids))
        )

    async def delete_by_settlement_id(self, settlement_id: UUID) -> int:
        return await self._delete_where(
            SettlementTransactionLinkModel.settlement_id == str(settlement_id)
        )

    async def delete_by_transaction_id(self, transaction_id: UUID) -> int:
        return await self._delete_where(
            SettlementTransactionLinkModel.transaction_id == str(transaction_id)
        )

    async def delete_by_settlement_and_transaction(
        self, settlement_id: UUID, transaction_id: UUID
    ) -> int:
        return await self._delete_where(
            SettlementTransactionLinkModel.settlement_id == str(settlement_id),
            SettlementTransactionLinkModel.transaction_id == str(transaction_id),
        )
