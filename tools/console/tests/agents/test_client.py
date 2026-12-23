"""DaemonClient against the fake daemon: one start for concurrent calls, subscribe's error line."""

import asyncio

import pytest
from fakes.fake_daemon import FakeDaemon

from signal_console.agents.client import DaemonClient, DaemonError


@pytest.fixture
async def daemon(tmp_path):
    fake = FakeDaemon(tmp_path)
    yield fake
    await fake.stop()


async def test_concurrent_calls_while_down_start_one_daemon(daemon, tmp_path):
    client = DaemonClient(tmp_path, daemon.port, daemon.spawn)
    await asyncio.gather(client.call("ensure_main"), client.call("ensure_main"))
    assert daemon.spawns == 1


async def test_subscribe_yields_events_then_raises_the_error_line(daemon, tmp_path):
    client = DaemonClient(tmp_path, daemon.port, daemon.spawn)
    seen = []
    with pytest.raises(DaemonError, match="too slow"):
        async for event in client.subscribe("console"):
            seen.append(event)
    assert seen == [{"type": "note", "text": "hi"}]
