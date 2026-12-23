"""EventBus: a slow subscriber is dropped without holding up the publisher or other subscribers."""

import pytest

from claude_sessions.daemon.events import EventBus


@pytest.mark.asyncio
async def test_a_slow_subscriber_is_dropped_and_the_others_keep_everything() -> None:
    bus = EventBus()
    slow = bus.subscribe("console", snapshot=[{"type": "snapshot"}], max_queued=2)
    fast = bus.subscribe("other")

    # publish never waits, even with the slow queue full.
    for n in range(3):
        bus.publish("s-1", None, "delta", {"message_id": "m", "part": 0, "text": str(n)})

    assert slow.is_dropped
    # The dropped subscriber still reads its snapshot, then nothing it missed.
    assert [line["type"] async for line in slow] == ["snapshot"]
    fast.close()
    assert [event["seq"] async for event in fast] == [1, 2, 3]
    assert bus.last_seq("s-1") == 3
