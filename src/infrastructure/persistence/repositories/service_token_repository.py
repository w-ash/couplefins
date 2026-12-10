from datetime import datetime
from uuid import UUID

from sqlalchemy import select

from src.domain.entities.service_token import ServiceToken
from src.infrastructure.persistence.models.service_token_model import (
    ServiceTokenModel,
)
from src.infrastructure.persistence.repositories.base import (
    NoDeleteRepository,
    optional_str,
    optional_uuid,
)


def _dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


class ServiceTokenRepository(NoDeleteRepository[ServiceToken, ServiceTokenModel]):
    _model_class = ServiceTokenModel

    @staticmethod
    def _to_domain(model: ServiceTokenModel) -> ServiceToken:
        return ServiceToken(
            id=UUID(model.id),
            name=model.name,
            role=model.role,
            scopes=tuple(model.scopes.split()),
            for_person_id=optional_uuid(model.for_person_id),
            token_hash=model.token_hash,
            last_four=model.last_four,
            note=model.note,
            created_at=datetime.fromisoformat(model.created_at),
            created_by_person_id=optional_uuid(model.created_by_person_id),
            expires_at=datetime.fromisoformat(model.expires_at),
            last_used_at=_dt(model.last_used_at),
            last_used_route=model.last_used_route,
            rotated_from_id=optional_uuid(model.rotated_from_id),
            overlap_ends_at=_dt(model.overlap_ends_at),
            revoked_at=_dt(model.revoked_at),
            revoked_by_person_id=optional_uuid(model.revoked_by_person_id),
            failed_uses=model.failed_uses,
            last_failed_at=_dt(model.last_failed_at),
            last_failed_reason=model.last_failed_reason,
        )

    @staticmethod
    def _to_model(entity: ServiceToken) -> ServiceTokenModel:
        return ServiceTokenModel(
            id=str(entity.id),
            name=entity.name,
            role=entity.role,
            scopes=" ".join(entity.scopes),
            for_person_id=optional_str(entity.for_person_id),
            token_hash=entity.token_hash,
            last_four=entity.last_four,
            note=entity.note,
            created_at=entity.created_at.isoformat(),
            created_by_person_id=optional_str(entity.created_by_person_id),
            expires_at=entity.expires_at.isoformat(),
            last_used_at=_iso(entity.last_used_at),
            last_used_route=entity.last_used_route,
            rotated_from_id=optional_str(entity.rotated_from_id),
            overlap_ends_at=_iso(entity.overlap_ends_at),
            revoked_at=_iso(entity.revoked_at),
            revoked_by_person_id=optional_str(entity.revoked_by_person_id),
            failed_uses=entity.failed_uses,
            last_failed_at=_iso(entity.last_failed_at),
            last_failed_reason=entity.last_failed_reason,
        )

    async def get_by_hash(self, token_hash: str) -> ServiceToken | None:
        stmt = select(ServiceTokenModel).where(
            ServiceTokenModel.token_hash == token_hash
        )
        model = (await self._session.execute(stmt)).scalar_one_or_none()
        return self._to_domain(model) if model else None

    async def get_current_by_name(self, name: str) -> list[ServiceToken]:
        stmt = select(ServiceTokenModel).where(
            ServiceTokenModel.name == name,
            ServiceTokenModel.revoked_at.is_(None),
            ServiceTokenModel.overlap_ends_at.is_(None),
        )
        result = await self._session.execute(stmt)
        return [self._to_domain(m) for m in result.scalars().all()]

    async def list_all(self) -> list[ServiceToken]:
        stmt = select(ServiceTokenModel).order_by(
            ServiceTokenModel.created_at.desc(), ServiceTokenModel.id
        )
        result = await self._session.execute(stmt)
        return [self._to_domain(m) for m in result.scalars().all()]
