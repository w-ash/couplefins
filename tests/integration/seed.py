from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities.co_owned_asset import CoOwnedAsset
from src.domain.entities.loan import Loan
from src.domain.entities.person import Person
from src.domain.entities.transaction import Transaction
from src.domain.entities.upload import Upload
from src.domain.parsing.importer import accounts_named_by
from src.infrastructure.persistence.repositories.account_repository import (
    AccountRepository,
)
from src.infrastructure.persistence.repositories.co_owned_asset_repository import (
    CoOwnedAssetRepository,
)
from src.infrastructure.persistence.repositories.loan_repository import (
    LoanRepository,
)
from src.infrastructure.persistence.repositories.person_repository import (
    PersonRepository,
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
    make_co_owned_asset,
    make_loan,
    make_upload,
)


async def save_transactions(
    session: AsyncSession, transactions: list[Transaction]
) -> list[Transaction]:
    """Save transactions and the personal account each one names."""
    await AccountRepository(session).add_missing(accounts_named_by(transactions))
    return await TransactionRepository(session).save_batch(transactions)


async def seed_person(session: AsyncSession, *persons: Person) -> None:
    """Save the persons; Alice when none is given."""
    await PersonRepository(session).save_batch(list(persons or (ALICE,)))


async def seed_upload(session: AsyncSession, *, couple: bool = False) -> Upload:
    """Save Alice (and Bob when `couple`) and an upload of Alice's."""
    await seed_person(session, *((ALICE, BOB) if couple else ()))
    upload = make_upload(person_id=ALICE.id)
    await UploadRepository(session).save(upload)
    return upload


async def seed_asset(session: AsyncSession) -> CoOwnedAsset:
    """Save a co-owned asset."""
    asset = make_co_owned_asset()
    await CoOwnedAssetRepository(session).save(asset)
    return asset


async def seed_loan(session: AsyncSession, asset: CoOwnedAsset) -> Loan:
    """Save a loan on the asset."""
    loan = make_loan(asset_id=asset.id)
    await LoanRepository(session).save(loan)
    return loan
