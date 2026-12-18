"""The broadcast stream behind ``/api/v1/events``: each frame's data is the message object."""

import asyncio
import json

from src.infrastructure.events.event_bus import event_bus
from src.interface.api.routes.events import sse_events


async def test_broadcast_reaches_the_stream_as_an_object() -> None:
    stream = sse_events()
    first = asyncio.ensure_future(anext(aiter(stream)))
    await asyncio.sleep(0)
    event_bus.broadcast_home([])

    event = await asyncio.wait_for(first, timeout=1)
    await stream.aclose()  # pyright: ignore[reportAttributeAccessIssue]

    assert event.raw_data is not None
    assert json.loads(event.raw_data) == {"entity": "home", "kinds": [], "ids": []}
