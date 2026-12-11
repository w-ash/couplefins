import uuid

from attrs import define
from structlog.stdlib import get_logger

from src.domain.entities.settlement_merchant import SettlementMerchant
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

logger = get_logger()

_DEFAULT_MERCHANTS = [
    ("Venmo", "venmo"),
    ("Zelle", "zelle"),
    ("Cash App", "cash app"),
]


@define(frozen=True, slots=True)
class SeedSettlementMerchantsCommand:
    """Parameterless -- exists for API uniformity."""


@define(slots=True)
class SeedSettlementMerchantsUseCase:
    async def execute(
        self, _command: SeedSettlementMerchantsCommand, uow: UnitOfWorkProtocol
    ) -> None:
        async with uow:
            existing_count = await uow.settlement_merchants.count()
            if existing_count > 0:
                logger.info(
                    "settlement_merchants_skipped", existing_count=existing_count
                )
                return

            merchants = [
                SettlementMerchant(id=uuid.uuid4(), name=name, merchant_pattern=pattern)
                for name, pattern in _DEFAULT_MERCHANTS
            ]
            await uow.settlement_merchants.save_batch(merchants)
            await uow.commit()
            logger.info("settlement_merchants_seeded", count=len(merchants))


async def seed_settlement_merchants(uow: UnitOfWorkProtocol) -> None:
    await SeedSettlementMerchantsUseCase().execute(
        SeedSettlementMerchantsCommand(), uow
    )
