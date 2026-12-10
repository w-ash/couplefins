from typing import Protocol

from src.domain.entities.money_snapshot import AreaSnapshot, CostLineSnapshot


class MoneySnapshotRepositoryProtocol(Protocol):
    async def add(
        self, areas: list[AreaSnapshot], lines: list[CostLineSnapshot]
    ) -> None: ...
    # The newest push's rows, or empty lists before the first push.
    async def newest(self) -> tuple[list[AreaSnapshot], list[CostLineSnapshot]]: ...
    # Every date's newest push of area rows, oldest date first, for trends.
    async def area_history(self) -> list[AreaSnapshot]: ...
