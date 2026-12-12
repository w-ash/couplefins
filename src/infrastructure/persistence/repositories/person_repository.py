from uuid import UUID

from sqlalchemy import func

from src.domain.entities.person import THEME_PREFERENCES, Person
from src.domain.literals import parse_literal
from src.infrastructure.persistence.models.person_model import PersonModel
from src.infrastructure.persistence.repositories.base import BaseRepository


class PersonRepository(BaseRepository[Person, PersonModel]):
    _model_class = PersonModel

    @staticmethod
    def _to_domain(model: PersonModel) -> Person:
        return Person(
            id=UUID(model.id),
            name=model.name,
            adjustment_account=model.adjustment_account,
            password_hash=model.password_hash,
            theme_preference=parse_literal(
                model.theme_preference, THEME_PREFERENCES, "theme preference"
            ),
            chat_voice=model.chat_voice,
            apple_sub=model.apple_sub,
            session_version=model.session_version,
        )

    @staticmethod
    def _to_model(entity: Person) -> PersonModel:
        return PersonModel(
            id=str(entity.id),
            name=entity.name,
            adjustment_account=entity.adjustment_account,
            password_hash=entity.password_hash,
            theme_preference=entity.theme_preference,
            chat_voice=entity.chat_voice,
            apple_sub=entity.apple_sub,
            session_version=entity.session_version,
        )

    async def lock(self, id: UUID) -> Person | None:
        return await self._first(
            self
            ._select(PersonModel.id == str(id))
            .with_for_update()
            .execution_options(populate_existing=True)
        )

    async def get_by_name(self, name: str) -> Person | None:
        return await self._first(
            self._select(func.lower(PersonModel.name) == name.lower())
        )

    async def get_by_apple_sub(self, apple_sub: str) -> Person | None:
        return await self._first(self._select(PersonModel.apple_sub == apple_sub))
