"""A fake sessions daemon on loopback for the relay tests: the real wire format, scripted events.

It answers `ensure_main`, `send`, `interrupt` and `clear` like the daemon, and
streams whatever the test publishes to every `subscribe` connection. Test
modules can't import this file, so the ids and `event()` are on the fixture.
"""

import asyncio
import json

import pytest_asyncio

from audiohub.main_link import DaemonClient

TOKEN = "test-token"
MAIN_ID = "s-main0001"
OUR_TURN = "t-ours0001"
OTHER_TURN = "t-other001"


class FakeDaemon:
    """Records every request in `calls`; `send` replies with `sent`, then publishes `after_send`.

    `client` is a DaemonClient pointed at it once `start()` returns.
    """

    MAIN_ID, OUR_TURN, OTHER_TURN = MAIN_ID, OUR_TURN, OTHER_TURN

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict]] = []
        self.sent = {"turn_id": OUR_TURN, "queued": False}
        self.after_send: list[dict] = []
        self._subscribers: list[asyncio.StreamWriter] = []
        self._server: asyncio.Server | None = None

    @staticmethod
    def event(kind: str, turn_id: str | None, agent: str = MAIN_ID, **fields) -> dict:
        """One event line, e.g. event("delta", OUR_TURN, message_id="m1", part=0, text="Hi.")."""
        return {"type": kind, "agent": agent, "seq": 0, "turn_id": turn_id, **fields}

    @property
    def ops(self) -> list[str]:
        return [op for op, _ in self.calls]

    async def start(self, tmp_path) -> None:
        """Listen on a free port, with its token file in tmp_path."""
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        port = self._server.sockets[0].getsockname()[1]
        (tmp_path / f"token-{port}").write_text(TOKEN, encoding="utf-8")
        self.client = DaemonClient(tmp_path, port)

    def close(self) -> None:
        for writer in self._subscribers:
            writer.close()
        self._server.close()

    def publish(self, *events: dict) -> None:
        for writer in self._subscribers:
            for line in events:
                writer.write(json.dumps(line).encode() + b"\n")

    async def _handle(self, reader, writer) -> None:
        request = json.loads(await reader.readline())
        assert request["token"] == TOKEN
        op, args = request["op"], request["args"]
        self.calls.append((op, args))
        results = {"ensure_main": {"id": MAIN_ID}, "send": self.sent}
        writer.write(json.dumps({"ok": True, "result": results.get(op, {})}).encode() + b"\n")
        if op == "subscribe":
            self._subscribers.append(writer)
            self.publish({"type": "snapshot", "tree": []})
            return
        await writer.drain()
        if op == "send":
            self.publish(*self.after_send)
        writer.close()


@pytest_asyncio.fixture
async def daemon(tmp_path):
    """A started FakeDaemon."""
    fake = FakeDaemon()
    await fake.start(tmp_path)
    yield fake
    fake.close()
