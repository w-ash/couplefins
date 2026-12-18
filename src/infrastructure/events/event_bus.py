import asyncio
from collections.abc import AsyncGenerator, Iterable
import contextlib
import json
from typing import Literal
from uuid import UUID

type BroadcastEntity = Literal[
    "settlements",
    "transactions",
    "uploads",
    "reconciliation",
    "budgets",
    "category_groups",
    "accounts",
    "house",
    "tokens",
    "home",
]


class EventBus:
    """In-memory SSE event bus. One asyncio.Queue per connected client."""

    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[str]] = []

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        with contextlib.suppress(ValueError):
            self._subscribers.remove(queue)

    def _send(self, message: str) -> None:
        for queue in self._subscribers:
            with contextlib.suppress(asyncio.QueueFull):
                queue.put_nowait(message)

    def broadcast(self, *entities: BroadcastEntity) -> None:
        """Tell every client that each of `entities` changed, one message each."""
        for entity in entities:
            self._send(json.dumps({"entity": entity}))

    def broadcast_home(self, touched: Iterable[tuple[str, UUID]]) -> None:
        """Tell every client that the home records changed, naming the record kinds
        and ids the write touched; both are empty for a write with no change rows."""
        pairs = list(touched)
        kinds = list(dict.fromkeys(kind for kind, _ in pairs))
        ids = list(dict.fromkeys(str(record_id) for _, record_id in pairs))
        self._send(json.dumps({"entity": "home", "kinds": kinds, "ids": ids}))

    def broadcast_progress(
        self,
        operation: str,
        current: int,
        total: int,
        detail: str,
    ) -> None:
        self._send(
            json.dumps({
                "type": "progress",
                "operation": operation,
                "current": current,
                "total": total,
                "detail": detail,
            })
        )

    @staticmethod
    async def stream(queue: asyncio.Queue[str]) -> AsyncGenerator[str]:
        try:
            while True:
                yield await queue.get()
        except asyncio.CancelledError:
            return


event_bus = EventBus()
