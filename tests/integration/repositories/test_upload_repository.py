from datetime import date
from decimal import Decimal

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.upload import MANUAL_IMPORTER
from src.domain.months import month_bounds
from src.infrastructure.persistence.repositories.account_repository import (
    AccountRepository,
)
from src.infrastructure.persistence.repositories.transaction_repository import (
    TransactionRepository,
)
from src.infrastructure.persistence.repositories.upload_repository import (
    UploadRepository,
)
from tests.fixtures.factories import (
    ALICE,
    BOB,
    make_joint_account,
    make_person,
    make_transaction,
    make_upload,
)
from tests.integration.seed import save_transactions, seed_person, seed_upload


async def test_uploads_with_transactions_in_range(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)

    await seed_person(db_session)

    jan_upload = make_upload(person_id=ALICE.id, filename="jan.csv")
    feb_upload = make_upload(person_id=ALICE.id, filename="feb.csv")
    await up_repo.save_batch([jan_upload, feb_upload])

    jan_tx = make_transaction(
        upload_id=jan_upload.id,
        date=date(2026, 1, 15),
        payer_person_id=ALICE.id,
        amount=Decimal("-50.00"),
    )
    feb_tx = make_transaction(
        upload_id=feb_upload.id,
        date=date(2026, 2, 10),
        payer_person_id=ALICE.id,
        amount=Decimal("-30.00"),
    )
    await save_transactions(db_session, [jan_tx, feb_tx])
    await db_session.commit()

    result = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [ALICE.id], date(2026, 1, 1), date(2026, 1, 31)
    )
    assert len(result) == 1
    assert result[0].id == jan_upload.id


async def test_excludes_out_of_range(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)

    upload = await seed_upload(db_session)

    tx = make_transaction(
        upload_id=upload.id,
        date=date(2026, 3, 15),
        payer_person_id=ALICE.id,
    )
    await save_transactions(db_session, [tx])
    await db_session.commit()

    result = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [ALICE.id], date(2026, 1, 1), date(2026, 1, 31)
    )
    assert result == []


async def test_excludes_other_persons(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)

    await seed_person(db_session, ALICE, BOB)

    bob_upload = make_upload(person_id=BOB.id)
    await up_repo.save(bob_upload)

    tx = make_transaction(
        upload_id=bob_upload.id,
        date=date(2026, 1, 15),
        payer_person_id=BOB.id,
    )
    await save_transactions(db_session, [tx])
    await db_session.commit()

    result = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [ALICE.id], date(2026, 1, 1), date(2026, 1, 31)
    )
    assert result == []


async def test_empty_person_ids(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)
    result = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [], date(2026, 1, 1), date(2026, 1, 31)
    )
    assert result == []


async def test_get_all_with_transaction_counts(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)

    await seed_person(db_session, ALICE, BOB)

    alice_upload = make_upload(person_id=ALICE.id, filename="alice-jan.csv")
    bob_upload = make_upload(person_id=BOB.id, filename="bob-jan.csv")
    await up_repo.save_batch([alice_upload, bob_upload])

    tx1 = make_transaction(
        upload_id=alice_upload.id,
        date=date(2026, 1, 10),
        payer_person_id=ALICE.id,
        amount=Decimal("-50.00"),
        tags=("shared",),
    )
    tx2 = make_transaction(
        upload_id=alice_upload.id,
        date=date(2026, 1, 20),
        payer_person_id=ALICE.id,
        amount=Decimal("-30.00"),
        tags=(),
        payer_percentage=100,
        household=False,
    )
    tx3 = make_transaction(
        upload_id=bob_upload.id,
        date=date(2026, 1, 15),
        payer_person_id=BOB.id,
        amount=Decimal("-100.00"),
        tags=("shared",),
    )
    await save_transactions(db_session, [tx1, tx2, tx3])
    await db_session.commit()

    result = await up_repo.get_all_with_transaction_counts()

    assert len(result) == 2
    by_filename = {r.upload.filename: r for r in result}
    alice_row = by_filename["alice-jan.csv"]
    assert alice_row.transaction_count == 2
    assert alice_row.household_count == 1
    assert alice_row.date_range_start == date(2026, 1, 10)
    assert alice_row.date_range_end == date(2026, 1, 20)

    bob_row = by_filename["bob-jan.csv"]
    assert bob_row.transaction_count == 1
    assert bob_row.household_count == 1
    assert bob_row.date_range_start == date(2026, 1, 15)
    assert bob_row.date_range_end == date(2026, 1, 15)


async def test_get_all_with_transaction_counts_empty_upload(
    db_session: AsyncSession,
) -> None:
    up_repo = UploadRepository(db_session)

    person = make_person(name="Test")
    await seed_person(db_session, person)

    upload = make_upload(person_id=person.id, filename="empty.csv")
    await up_repo.save(upload)
    await db_session.commit()

    result = await up_repo.get_all_with_transaction_counts()

    assert len(result) == 1
    assert result[0].transaction_count == 0
    assert result[0].household_count == 0
    assert result[0].date_range_start is None
    assert result[0].date_range_end is None


async def test_no_duplicate_uploads(db_session: AsyncSession) -> None:
    up_repo = UploadRepository(db_session)

    upload = await seed_upload(db_session)

    tx1 = make_transaction(
        upload_id=upload.id,
        date=date(2026, 1, 10),
        payer_person_id=ALICE.id,
        merchant="Store A",
    )
    tx2 = make_transaction(
        upload_id=upload.id,
        date=date(2026, 1, 20),
        payer_person_id=ALICE.id,
        merchant="Store B",
    )
    await save_transactions(db_session, [tx1, tx2])
    await db_session.commit()

    result = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [ALICE.id], date(2026, 1, 1), date(2026, 1, 31)
    )
    assert len(result) == 1
    assert result[0].id == upload.id


async def test_manual_uploads_are_neither_history_nor_an_import(
    db_session: AsyncSession,
) -> None:
    """US-HOUSE-11: a manual upload holds hand-entered rows; it is left out
    of Upload history and never counts as the person's upload for a month."""
    up_repo = UploadRepository(db_session)
    await seed_person(db_session, ALICE, BOB)
    imported = make_upload(person_id=ALICE.id, filename="alice-jan.csv")
    manual = make_upload(person_id=BOB.id, importer=MANUAL_IMPORTER)
    await up_repo.save_batch([imported, manual])
    await save_transactions(
        db_session,
        [make_transaction(upload_id=imported.id, payer_person_id=ALICE.id)],
    )
    await AccountRepository(db_session).add_missing([make_joint_account("Escrow")])
    await TransactionRepository(db_session).save_batch([
        make_transaction(
            upload_id=manual.id, joint=True, account="Escrow", is_excluded=True
        )
    ])
    await db_session.commit()

    history = await up_repo.get_all_with_transaction_counts()
    in_range = await up_repo.get_by_person_ids_with_transactions_in_date_range(
        [ALICE.id, BOB.id], date(2026, 1, 1), date(2026, 1, 31)
    )

    assert [h.upload.id for h in history] == [imported.id]
    assert [u.id for u in in_range] == [imported.id]


async def test_a_month_range_holds_its_first_and_last_day(
    db_session: AsyncSession,
) -> None:
    """A month's bounds find the uploads with a row on its first or last day."""
    up_repo = UploadRepository(db_session)
    await seed_person(db_session, ALICE, BOB)
    dated = {
        date(2025, 12, 31): make_upload(person_id=ALICE.id),
        date(2026, 1, 31): make_upload(person_id=ALICE.id),
        date(2026, 2, 1): make_upload(person_id=ALICE.id),
        date(2026, 2, 28): make_upload(person_id=ALICE.id),
    }
    await up_repo.save_batch(list(dated.values()))
    await save_transactions(
        db_session,
        [
            make_transaction(upload_id=u.id, date=d, payer_person_id=ALICE.id)
            for d, u in dated.items()
        ],
    )
    await db_session.commit()

    for year, month in [(2025, 12), (2026, 1), (2026, 2), (2026, 3)]:
        found = await up_repo.get_by_person_ids_with_transactions_in_date_range(
            [ALICE.id, BOB.id], *month_bounds(year, month)
        )
        assert {u.id for u in found} == {
            u.id for d, u in dated.items() if (d.year, d.month) == (year, month)
        }
    assert (
        await up_repo.get_by_person_ids_with_transactions_in_date_range(
            [BOB.id], *month_bounds(2026, 1)
        )
        == []
    )
