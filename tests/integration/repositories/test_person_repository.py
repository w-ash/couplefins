import attrs
from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.persistence.repositories.person_repository import (
    PersonRepository,
)
from tests.fixtures.factories import ALICE, BOB, make_person


async def test_save_and_retrieve_by_id(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)
    person = make_person(
        name="Alice",
        adjustment_account="Adjustments",
        password_hash="$argon2id$test-hash",
    )

    await repo.save(person)
    await db_session.commit()

    assert await repo.get_by_id(person.id) == person


async def test_save_batch_and_get_all(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)

    saved = await repo.save_batch([ALICE, BOB])
    await db_session.commit()

    assert len(saved) == 2
    all_persons = await repo.get_all()
    assert len(all_persons) == 2
    names = {p.name for p in all_persons}
    assert names == {"Alice", "Bob"}


async def test_an_update_never_reorders_the_people(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)
    await repo.save_batch([ALICE, BOB])
    await db_session.commit()

    for person in (ALICE, BOB, ALICE):
        await repo.save(attrs.evolve(person, theme_preference="dark"))
        await db_session.commit()
        assert [p.name for p in await repo.get_all()] == ["Alice", "Bob"]
        assert [p.name for p in await repo.get_by_ids([BOB.id, ALICE.id])] == [
            "Alice",
            "Bob",
        ]


async def test_get_by_id_returns_none_for_missing(db_session: AsyncSession) -> None:
    import uuid

    repo = PersonRepository(db_session)
    assert await repo.get_by_id(uuid.uuid4()) is None


async def test_get_by_name_case_insensitive(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)
    await repo.save(ALICE)
    await db_session.commit()

    found = await repo.get_by_name("alice")
    assert found is not None
    assert found.name == "Alice"


async def test_get_by_name_returns_none_for_missing(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)
    assert await repo.get_by_name("Nobody") is None


async def test_save_upserts_existing(db_session: AsyncSession) -> None:
    repo = PersonRepository(db_session)
    person = ALICE

    await repo.save(person)
    await db_session.commit()

    updated = make_person(id=person.id, name="Alice Updated")
    await repo.save(updated)
    await db_session.commit()

    found = await repo.get_by_id(person.id)
    assert found is not None
    assert found.name == "Alice Updated"
    assert await repo.count() == 1
