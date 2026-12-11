from datetime import date, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import ColumnElement, case, func, select

from src.domain.entities.upload import MANUAL_IMPORTER, Upload, UploadWithCounts
from src.infrastructure.persistence.models.transaction_model import TransactionModel
from src.infrastructure.persistence.models.upload_model import UploadModel
from src.infrastructure.persistence.repositories.base import (
    BaseRepository,
    id_strs,
    optional_date,
)

type _UploadCountsRow = tuple[UploadModel, int, int | None, str | None, str | None]


class UploadRepository(BaseRepository[Upload, UploadModel]):
    _model_class = UploadModel

    @staticmethod
    def _to_domain(model: UploadModel) -> Upload:
        return Upload(
            id=UUID(model.id),
            person_id=UUID(model.person_id),
            filename=model.filename,
            uploaded_at=datetime.fromisoformat(model.uploaded_at),
            importer=model.importer,
            content_sha256=model.content_sha256,
        )

    @staticmethod
    def _to_model(entity: Upload) -> UploadModel:
        return UploadModel(
            id=str(entity.id),
            person_id=str(entity.person_id),
            filename=entity.filename,
            uploaded_at=entity.uploaded_at.isoformat(),
            importer=entity.importer,
            content_sha256=entity.content_sha256,
        )

    async def get_by_person_ids_with_transactions_in_date_range(
        self, person_ids: list[UUID], start_date: date, end_date: date
    ) -> list[Upload]:
        if not person_ids:
            return []
        subq = (
            select(TransactionModel.upload_id)
            .where(
                TransactionModel.date >= start_date.isoformat(),
                TransactionModel.date <= end_date.isoformat(),
            )
            .distinct()
            .subquery()
        )
        # By uploader, not payer: a joint account's rows have no payer. A
        # manual upload is no import, so it never counts as one.
        return await self._where(
            UploadModel.person_id.in_(id_strs(person_ids)),
            UploadModel.id.in_(select(subq)),
            self._imported(),
        )

    @staticmethod
    def _imported() -> ColumnElement[bool]:
        """The uploads that read a file: all but the manual ones."""
        return UploadModel.importer != MANUAL_IMPORTER

    async def get_all_with_transaction_counts(self) -> list[UploadWithCounts]:
        """Upload history: every import, newest first. Manual uploads hold
        hand-entered rows, read no file, and are left out."""
        tx = TransactionModel
        stmt = (
            select(
                UploadModel,
                func.count(tx.id),
                func.sum(case((tx.household.is_(True), 1), else_=0)),
                func.min(tx.date),
                func.max(tx.date),
            )
            .outerjoin(tx, UploadModel.id == tx.upload_id)
            .where(self._imported())
            .group_by(UploadModel.id)
            .order_by(UploadModel.uploaded_at.desc())
        )
        rows = cast(list[_UploadCountsRow], (await self._session.execute(stmt)).all())
        return [
            UploadWithCounts(
                upload=self._to_domain(model),
                transaction_count=tx_count,
                household_count=hh_count or 0,
                date_range_start=optional_date(dr_start),
                date_range_end=optional_date(dr_end),
            )
            for model, tx_count, hh_count, dr_start, dr_end in rows
        ]
