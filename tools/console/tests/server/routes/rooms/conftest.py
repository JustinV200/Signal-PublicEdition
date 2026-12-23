"""Fixtures for the rooms routes: a fake rooms daemon behind the console, and the page."""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

import pytest
import pytest_asyncio
from aiohttp import ClientResponse
from fakes.fake_rooms_daemon import FakeRoomsDaemon

from signal_console.rooms.daemon import client as client_module
from signal_console.rooms.daemon import reply
from signal_console.rooms.errors import daemon_timeout, error_for
from signal_console.rooms.reads.calls import limits
from signal_console.server.tool_pages import ACTIVITY_DIR, ActivityLog


@dataclass
class RoomsPage:
    """What the logged-in page does, and what it would have been told."""

    console: Any  # the `console` fixture's Console
    queue: asyncio.Queue
    confirm: Any  # the FakeConfirm behind the gate
    seen: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    async def get(self, path: str) -> ClientResponse:
        return await self.console.client.get(path, headers=self.console.page_headers())

    async def post(self, path: str, body: Any) -> ClientResponse:
        return await self.console.client.post(path, json=body, headers=self.console.page_headers())

    def events(self) -> list[tuple[str, dict[str, Any]]]:
        """The room.* events published so far."""
        while not self.queue.empty():
            name, data = self.queue.get_nowait()
            if name.startswith("room."):
                self.seen.append((name, data))
        return list(self.seen)

    def activity(self) -> list[dict[str, Any]]:
        """The Rooms page's activity rows, newest first."""
        log = ActivityLog(self.console.state_dir / ACTIVITY_DIR)
        return log.read("rooms", limit=200)[0]


@pytest_asyncio.fixture
async def rooms_daemon(console) -> AsyncIterator[FakeRoomsDaemon]:
    # The folder the console fixture's rooms service reads.
    daemon = FakeRoomsDaemon(console.state_dir / "rooms-daemon")
    await daemon.start()
    yield daemon
    await daemon.stop()


class FakeConfirm:
    """The desktop dialog: `answers` are given in order; `dialogs` holds what was shown.

    `while_open` runs while a dialog is "up". A dialog with no answer left is refused and
    fails the test.
    """

    def __init__(self) -> None:
        self.answers: list[bool] = []
        self.dialogs: list[tuple[str, str]] = []
        self.while_open: Any = None
        self.unexpected = 0

    async def __call__(self, title: str, message: str) -> bool:
        self.dialogs.append((title, message))
        if self.while_open:
            self.while_open()
        if not self.answers:
            self.unexpected += 1
            return False
        return self.answers.pop(0)


@pytest_asyncio.fixture
async def rooms_page(console) -> AsyncIterator[RoomsPage]:
    queue = console.services.events.subscribe()
    confirm = console.services.rooms.gate.confirm = FakeConfirm()
    yield RoomsPage(console, queue, confirm)
    console.services.events.unsubscribe(queue)
    assert not confirm.unexpected, "a dialog opened that the test didn't answer"


@pytest.fixture
def scaled(monkeypatch):
    """The real 4 s an extra, 10 s in all and 10 s for the client, ten times faster."""
    monkeypatch.setattr(limits, "EXTRA_LIMIT_S", 0.4)
    monkeypatch.setattr(limits, "EXTRAS_TOTAL_S", 1.0)
    monkeypatch.setattr(reply, "timeout_for", lambda path: 1.0)


@pytest_asyncio.fixture
async def busy(monkeypatch, rooms_daemon) -> AsyncIterator[set[Any]]:
    """Simulated time, so forty rooms can be run with the real limits in no time.

    The loop's clock jumps to the next timer whenever nothing else is ready (it stands still
    while a thread works, so a file read can't time out), and the daemon's
    calls are answered here, without sockets. A path in the returned set (or (path, room), for one
    room's) hangs until the client's own 10 s.
    """
    loop = asyncio.get_running_loop()
    now, select, run_in_executor = loop.time(), loop._selector.select, loop.run_in_executor
    in_threads: set[Any] = set()
    hung: set[Any] = set()

    def jump(timeout=None):
        nonlocal now
        if timeout and in_threads:
            return select(0.05)  # real time; the thread's end wakes the loop
        events = select(0 if timeout else timeout)
        if timeout and not events:
            now += timeout
        return events

    def in_thread(*args):
        future = run_in_executor(*args)
        in_threads.add(future)
        future.add_done_callback(in_threads.discard)
        return future

    async def post_once(session, record, path, data):
        if not hung.isdisjoint({path, (path, json.loads(data).get("room"))}):
            await asyncio.sleep(10)
            raise daemon_timeout()
        await asyncio.sleep(0.1)
        status, answer = rooms_daemon._replies.get(path, (400, {"error": f"no route {path}"}))
        if status != 200:
            raise error_for(path, status, answer["error"])
        return answer(json.loads(data)) if callable(answer) else answer

    with monkeypatch.context() as patch:  # undone before the loop closes
        patch.setattr(loop, "time", lambda: now)
        patch.setattr(loop._selector, "select", jump)
        patch.setattr(loop, "run_in_executor", in_thread)
        patch.setattr(client_module, "post_once", post_once)
        yield hung
