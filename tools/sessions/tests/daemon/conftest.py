"""A daemon harness for the lifecycle tests: real manager, store and IPC server; fake SDK and hub.

By default sessions run through the real Claude adapter over a fake SDK client;
fake_adapter_daemon swaps in an adapter with no SDK at all.

The server listens on an ephemeral loopback port and tests talk to it with
the real ipc client, so requests go through the full wire protocol. Tests
that need context management start its service with run_context(), and
tests of main's keeper start it with run_main_keeper(). Agent waits go to a fake
scheduler CLI (`scheduler`) that is set up, switched on and started.
"""

import asyncio
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from signal_hub_notify import Notifier
from support.fake_scheduler import FakeSchedulerCli
from support.fakes import (
    FakeAdapter,
    FakeApprover,
    FakeClientFactory,
    RecordingHub,
    reply_with_echo,
)
from support.marked import FakeWindow

from claude_sessions.agents import AgentAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.config import Settings, throttled_mode_file
from claude_sessions.daemon import (
    DaemonServer,
    ListenSpec,
    ManagerDeps,
    SessionManager,
    SessionStore,
)
from claude_sessions.daemon.background import context as context_service
from claude_sessions.daemon.background import main_keeper as main_keeper_service
from claude_sessions.daemon.context import ContextKeeper
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.lifecycle import MainKeeper, return_waiting
from claude_sessions.daemon.owner_start import OwnerStarts
from claude_sessions.daemon.throttled_mode import ThrottledMode
from claude_sessions.daemon.waits import SchedulerLink, WaitRegistry
from claude_sessions.ipc import DaemonEndpoint, call_daemon, subscribe
from claude_sessions.tokens import read_token

HOST = "127.0.0.1"
# request_line's default: use the token the running daemon wrote.
DAEMON_TOKEN = object()
STATE_TIMEOUT_S = 5.0
POLL_S = 0.01
SCHEDULER_TOKEN = "test-scheduler-token"


class DaemonHarness:
    """One in-process daemon plus handles on its fakes."""

    def __init__(
        self, state_dir: Path, repo_root: Path, adapter: AgentAdapter | None = None
    ) -> None:
        self.factory = FakeClientFactory(reply_with_echo)
        # The Claude adapter reads self.factory at open(), so tests can swap its script.
        self.adapter = adapter or ClaudeAdapter(self.factory)
        self.approver = FakeApprover()
        # owner_start's confirm window, so no test can open a real one.
        self.window = FakeWindow()
        self.clock = 0.0  # Seconds, for owner_start's pause.
        self.hub = RecordingHub()
        self.transcript_cwds: dict[str, Path] = {}
        self.repo_root = repo_root
        self.token_file = state_dir / "token"
        self.token = ""
        hub_token_file = state_dir / "hub-token"
        hub_token_file.parent.mkdir(parents=True)
        hub_token_file.write_text("test-hub-token", encoding="ascii")
        self._notifier = Notifier(HOST, 1, hub_token_file, send=self.hub)
        self.records_file = state_dir / "agents.json"
        self.state_dir = state_dir
        self.private_file = state_dir / "private-agents.json"
        self._store = SessionStore(self.records_file, self.private_file)
        self.bus: EventBus | None = None
        self.manager: SessionManager | None = None
        self.server: DaemonServer | None = None
        self._services: list[asyncio.Task[None]] = []
        self.scheduler = FakeSchedulerCli(SCHEDULER_TOKEN)
        # A scheduler that is set up (.venv) and started (its token), and setup's Active file.
        self.scheduler_dir = state_dir.parent / "scheduler"
        (self.scheduler_dir / ".venv").mkdir(parents=True)
        (self.scheduler_dir / ".state").mkdir()
        (self.scheduler_dir / ".state" / "token").write_text(SCHEDULER_TOKEN, encoding="ascii")
        self.active_file = state_dir.parent / "active.json"

    async def start(self) -> None:
        """Load the store into a fresh manager and serve it."""
        # A fresh bus per start, as a restarted daemon has.
        self.bus = EventBus()
        deps = ManagerDeps(
            store=self._store,
            adapter=self.adapter,
            approver=self.approver,
            notifier=self._notifier,
            find_transcript_cwd=self.transcript_cwds.get,
            clock=time.time,
            repo_roots=(self.repo_root,),
            bus=self.bus,
            owner_starts=OwnerStarts(self.window.show, lambda: self.clock),
            # Built fresh at each start, so a restart reloads waits.json as the daemon does.
            waits=WaitRegistry(
                self.state_dir,
                SchedulerLink(self.scheduler_dir, self.active_file, self.scheduler),
            ),
            throttled_mode=ThrottledMode(throttled_mode_file(self.state_dir)),
        )
        self.manager = SessionManager(deps)
        self.manager.load()
        return_waiting(self.manager)
        self.server = DaemonServer(
            self.manager, ListenSpec(HOST, 0, self.token_file), on_shutdown=lambda: None
        )
        await self.server.start()
        # Read back like a real client, so the test sees what the server published.
        self.token = read_token(self.token_file)

    def rival_server(self) -> DaemonServer:
        """A second daemon aimed at the same port and token file as the running one."""
        return DaemonServer(
            self.manager, ListenSpec(HOST, self.server.port, self.token_file), lambda: None
        )

    async def crash_and_restart(self) -> None:
        """Replace the daemon without stopping its sessions, as after a crash."""
        await self.server.close()
        await self.start()

    async def close(self) -> None:
        await self.manager.owner_starts.close()
        await self.manager.stop_all()
        await self._stop_services()
        await self.server.close()
        await self._notifier.drain()

    async def run_context(self) -> None:
        """Start the context service, keeping handoff docs in the test's state folder."""
        keeper = ContextKeeper(self.bus, self.manager, Settings(state_dir=self.state_dir))
        self._services.append(asyncio.create_task(context_service.run(self.bus, keeper)))
        await asyncio.sleep(0)  # Let it subscribe.

    async def run_main_keeper(self) -> None:
        """Start main's keeper service with the default restart limit."""
        keeper = MainKeeper(self.bus, self.manager, Settings(state_dir=self.state_dir))
        self._services.append(asyncio.create_task(main_keeper_service.run(self.bus, keeper)))
        await asyncio.sleep(0)  # Let it subscribe.

    async def _stop_services(self) -> None:
        """Stop the services the test started, if any."""
        for service in self._services:
            service.cancel()
        if self._services:
            await asyncio.wait(self._services)

    async def call(self, op: str, **args: Any) -> Any:
        return await call_daemon(self._endpoint(), op, args)

    def subscribe(self, client: str = "console"):
        """The real client's event stream; aclose() it when done."""
        return subscribe(self._endpoint(), client)

    def _endpoint(self) -> DaemonEndpoint:
        return DaemonEndpoint(HOST, self.server.port, self.token)

    async def raw(self, line: bytes) -> list[dict[str, Any]]:
        """Send bytes that skip client validation; return all replies until the daemon hangs up."""
        reader, writer = await asyncio.open_connection(HOST, self.server.port)
        try:
            writer.write(line)
            await writer.drain()
            writer.write_eof()
            return [json.loads(reply) for reply in (await reader.read()).splitlines()]
        finally:
            writer.close()

    def request_line(
        self, op: str, args: dict[str, Any], token: str | None | object = DAEMON_TOKEN
    ) -> bytes:
        """A raw request line, with the daemon's token unless told otherwise (None: no token)."""
        payload: dict[str, Any] = {"op": op, "args": args}
        if token is DAEMON_TOKEN:
            token = self.token
        if token is not None:
            payload["token"] = token
        return json.dumps(payload).encode() + b"\n"

    async def wait_for_state(self, session_id: str, state: str) -> dict[str, Any]:
        """Poll status until the session reaches state; fail after STATE_TIMEOUT_S."""
        deadline = time.monotonic() + STATE_TIMEOUT_S
        while True:
            status = await self.call("status", id=session_id, last_n=10)
            if status["state"] == state:
                return status
            if time.monotonic() > deadline:
                pytest.fail(f"session never became {state}; last status {status}")
            await asyncio.sleep(POLL_S)

    async def until(self, is_done: Callable[[], bool]) -> None:
        """Wait until is_done() holds; fail after STATE_TIMEOUT_S."""
        deadline = time.monotonic() + STATE_TIMEOUT_S
        while not is_done():
            if time.monotonic() > deadline:
                pytest.fail("timed out waiting for the daemon")
            await asyncio.sleep(POLL_S)

    async def drain_notes(self) -> list[str]:
        """Wait for posted notes and return their texts."""
        await self._notifier.drain()
        return [note.text for note in self.hub.notes]


@pytest_asyncio.fixture
async def daemon(tmp_path: Path):
    harness = DaemonHarness(tmp_path / ".state", repo_root=tmp_path)
    await harness.start()
    yield harness
    await harness.close()


@pytest_asyncio.fixture
async def fake_adapter_daemon(tmp_path: Path):
    harness = DaemonHarness(tmp_path / ".state", repo_root=tmp_path, adapter=FakeAdapter())
    await harness.start()
    yield harness
    await harness.close()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    folder = tmp_path / "Demo"
    folder.mkdir()
    return folder
