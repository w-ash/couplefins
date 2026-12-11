"""The merchants whose rows are settlement payments between the couple,
such as Venmo or Zelle."""

import uuid

from attrs import define, field
from structlog.stdlib import get_logger

from src.application.use_cases._shared.command_validators import non_empty
from src.application.use_cases._shared.entity_lookup import require_by_id
from src.domain.entities.settlement_merchant import SettlementMerchant
from src.domain.repositories.unit_of_work import UnitOfWorkProtocol

logger = get_logger()

_DEFAULT_MERCHANTS = [
    ("Venmo", "venmo"),
    ("Zelle", "zelle"),
    ("Cash App", "cash app"),
]


@define(frozen=True, slots=True)
class CreateSettlementMerchantCommand:
    name: str = field(validator=non_empty)
    merchant_pattern: str = field(validator=non_empty)


async def seed_settlement_merchants(uow: UnitOfWorkProtocol) -> None:
    """Give a new database the common payment apps. Do nothing when a
    merchant exists."""
    existing_count = await uow.settlement_merchants.count()
    if existing_count > 0:
        logger.info("settlement_merchants_skipped", existing_count=existing_count)
        return

    merchants = [
        SettlementMerchant(id=uuid.uuid4(), name=name, merchant_pattern=pattern)
        for name, pattern in _DEFAULT_MERCHANTS
    ]
    await uow.settlement_merchants.save_batch(merchants)
    await uow.commit()
    logger.info("settlement_merchants_seeded", count=len(merchants))


async def list_settlement_merchants(
    uow: UnitOfWorkProtocol,
) -> list[SettlementMerchant]:
    """Every settlement merchant."""
    return await uow.settlement_merchants.get_all()


async def create_settlement_merchant(
    uow: UnitOfWorkProtocol, command: CreateSettlementMerchantCommand
) -> SettlementMerchant:
    """Add a settlement merchant."""
    merchant = SettlementMerchant(
        id=uuid.uuid4(), name=command.name, merchant_pattern=command.merchant_pattern
    )
    saved = await uow.settlement_merchants.save(merchant)
    await uow.commit()
    return saved


async def delete_settlement_merchant(
    uow: UnitOfWorkProtocol, merchant_id: uuid.UUID
) -> None:
    """Delete a settlement merchant. Raise NotFoundError when it does not
    exist."""
    await require_by_id(
        uow.settlement_merchants.get_by_id, merchant_id, "Settlement merchant"
    )
    await uow.settlement_merchants.delete(merchant_id)
    await uow.commit()
