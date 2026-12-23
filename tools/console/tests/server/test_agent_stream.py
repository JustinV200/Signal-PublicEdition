"""The agent stream on a real page stream: a delta reaches it within 1 s; presence follows pages."""

import asyncio
import json
import time

from fakes.fake_stream import FakeStream

from signal_console.agents.bridge import AgentBridge
from signal_console.server import SESSION_TOKEN_HEADER
from signal_console.server.routes import stream

DELTA = {
    "type": "delta",
    "agent": "main-id",
    "seq": 2,
    "turn_id": "t-1",
    "message_id": "msg-1",
    "part": 0,
    "text": "Hel",
}


async def _next_named(response, wanted: str) -> dict:
    name = None
    while True:
        line = (await response.content.readline()).decode().rstrip("\n")
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: ") and name == wanted:
            return json.loads(line.removeprefix("data: "))


async def test_first_delta_reaches_the_page_within_a_second(console):
    lines: asyncio.Queue = asyncio.Queue()
    services = console.services
    agent_bridge = AgentBridge(
        FakeStream([lines]), services.events, services.dispatcher.fail_dropped, console.presence
    )
    task = asyncio.create_task(agent_bridge.run())
    try:
        headers = {SESSION_TOKEN_HEADER: console.token}
        async with console.client.get("/api/events", headers=headers) as page:
            await asyncio.wait_for(_next_named(page, "tasks"), 2)  # connected and replayed
            started = time.monotonic()
            lines.put_nowait(DELTA)
            delta = await asyncio.wait_for(_next_named(page, "delta"), 1.0)
    finally:
        task.cancel()

    assert time.monotonic() - started < 1.0
    assert (delta["agent"], delta["messageId"], delta["text"]) == ("main-id", "msg-1", "Hel")


async def _wait_for_report(daemon, present: bool) -> None:
    for _ in range(300):
        if ("viewers", {"present": present}) in daemon.requests:
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"no viewers report {present}: {daemon.requests}")


async def test_presence_is_true_while_a_page_is_open(console, monkeypatch):
    # A closed page is noticed at the stream's next keepalive write.
    monkeypatch.setattr(stream, "KEEPALIVE_S", 0.05)
    reporter = asyncio.create_task(console.presence.run())
    try:
        headers = {SESSION_TOKEN_HEADER: console.token}
        async with console.client.get("/api/events", headers=headers):
            await _wait_for_report(console.daemon, True)
        await _wait_for_report(console.daemon, False)
    finally:
        reporter.cancel()

    reports = [args["present"] for op, args in console.daemon.requests if op == "viewers"]
    assert reports == [True, False]
