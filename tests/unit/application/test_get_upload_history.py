from datetime import UTC, date, datetime

from src.application.use_cases.uploads import get_upload_history
from tests.fixtures.factories import ALICE, BOB, make_upload
from tests.fixtures.mocks import make_mock_uow


async def test_enriches_with_person_names() -> None:
    uow = make_mock_uow(persons=[ALICE, BOB])

    from src.domain.entities.upload import UploadWithCounts

    uow.uploads.get_all_with_transaction_counts.return_value = [
        UploadWithCounts(
            upload=make_upload(
                person_id=ALICE.id,
                filename="alice-jan.csv",
                uploaded_at=datetime(2026, 1, 15, 10, 0, tzinfo=UTC),
            ),
            transaction_count=47,
            household_count=23,
            date_range_start=date(2026, 1, 1),
            date_range_end=date(2026, 1, 31),
        ),
        UploadWithCounts(
            upload=make_upload(
                person_id=BOB.id,
                filename="bob-jan.csv",
                uploaded_at=datetime(2026, 1, 14, 9, 0, tzinfo=UTC),
            ),
            transaction_count=38,
            household_count=19,
            date_range_start=date(2026, 1, 1),
            date_range_end=date(2026, 1, 28),
        ),
    ]

    result = await get_upload_history(uow)

    assert len(result) == 2
    assert result[0].person_name == "Alice"
    assert result[0].transaction_count == 47
    assert result[0].household_count == 23
    assert result[1].person_name == "Bob"
    assert result[1].filename == "bob-jan.csv"


async def test_empty_result() -> None:
    uow = make_mock_uow()
    uow.uploads.get_all_with_transaction_counts.return_value = []

    result = await get_upload_history(uow)

    assert result == []
