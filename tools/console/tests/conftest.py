"""Shared fixture: the console app on a real loopback test server, with fake status, daemon
and action tools (no real hub or whiteboard is ever touched)."""

import asyncio
import sys
import threading
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiohttp
import pytest
import pytest_asyncio
from aiohttp.test_utils import TestClient, TestServer
from fakes.fake_daemon import FakeDaemon
from signal_brief import BriefPaths

from signal_console.actions import ActionTools
from signal_console.agents import DaemonClient, MainChat, messages
from signal_console.agents.bridge import AgentBridge, ViewerPresence
from signal_console.desktop import DesktopKey
from signal_console.health import HealthPaths
from signal_console.hub import HubRecord
from signal_console.models import ModelFiles
from signal_console.paths import MODEL_RANKING_PATH
from signal_console.rooms import make_rooms_service
from signal_console.server import (
    SESSION_TOKEN_HEADER,
    ActionRunner,
    Dispatcher,
    EventHub,
    Services,
    SessionAuth,
    build_app,
)
from signal_console.server.tasks_feed import TasksFeed
from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot import status_cache_for
from signal_console.status import DeviceReader
from signal_console.updates import PostStepTools, UpdateService

LOCAL_KEY = "local-key-for-tests"
# A stand-in setup CLI: prints its arguments and stdin, exits with the code `exit=N` asks for.
FAKE_SETUP_CLI = Path(__file__).parent / "fakes" / "fake_setup_cli.py"


@dataclass
class FakeStatus:
    """Stands in for StatusWatcher: fixed state and one save."""

    saves_now: dict[str, str | None] = field(default_factory=lambda: {"lecture": None})
    board_reads: int = 0

    async def snapshot(self) -> dict[str, Any]:
        return {"voice": self.voice_status()}

    async def saves(self) -> dict[str, str | None]:
        self.board_reads += 1
        return dict(self.saves_now)

    async def refresh(self, *, read_boards: bool) -> None:
        pass

    def voice_status(self) -> dict[str, Any]:
        return {"running": False, "phase": "off", "startedBy": None}


@dataclass
class FakeTools:
    """Stands in for the hub, whiteboard and sleepmode CLIs: records calls, raises `error` if set.

    `gate`, when set, holds every whiteboard command until a test sets it;
    `hub_ready`, when set, holds a voice start's wait (which sets `hub_waiting`) until set;
    `hub_stopped`, when set, holds a voice stop until set.
    """

    calls: list[tuple[str, ...]] = field(default_factory=list)
    error: Exception | None = None
    gate: asyncio.Event | None = None
    hub_ready: threading.Event | None = None
    hub_waiting: threading.Event = field(default_factory=threading.Event)
    hub_stopped: threading.Event | None = None

    def start_hub(self, state_dir: Path) -> HubRecord:
        self._record(("hub", "start"))
        return HubRecord(42, 1.0)

    def wait_for_hub(self, state_dir: Path, record: HubRecord) -> bool:
        self.hub_waiting.set()
        if self.hub_ready is not None:
            self.hub_ready.wait(2)
        return True

    def stop_hub(self, state_dir: Path) -> bool:
        if self.hub_stopped is not None:
            self.hub_stopped.wait(2)
        return self._record(("hub", "stop"))

    async def run_whiteboard(self, args: Sequence[str]) -> str:
        if self.gate is not None:
            await self.gate.wait()
        self._record(("whiteboard", *args))
        return "calibrated: reprojection error 0.4 px\nboard outline found"

    async def run_sleepmode(self, args: Sequence[str]) -> str:
        self._record(("sleepmode", *args))
        return ""

    def as_tools(self) -> ActionTools:
        # By keyword for every field, so no real runner can stay wired by position.
        return ActionTools(
            start_hub=self.start_hub,
            stop_hub=self.stop_hub,
            run_whiteboard=self.run_whiteboard,
            wait_for_hub=self.wait_for_hub,
            run_sleepmode=self.run_sleepmode,
        )

    def _record(self, call: tuple[str, ...]) -> bool:
        self.calls.append(call)
        if self.error is not None:
            raise self.error
        return True


@dataclass
class Console:
    """The running test app and what its fakes saw.

    The web folder is state_dir / "dist", empty until a test builds a frontend there,
    and the whiteboard's state folder is state_dir / "whiteboard" (empty: the daemon is off).
    """

    client: TestClient
    services: Services
    status: FakeStatus
    state_dir: Path
    daemon: FakeDaemon
    token: str
    tools: FakeTools
    presence: ViewerPresence  # wired to the feed, but not running until a test runs it

    @property
    def origin(self) -> str:
        return f"http://127.0.0.1:{self.client.port}"

    def page_headers(self) -> dict[str, str]:
        """What the logged-in page sends on a POST."""
        return {"Origin": self.origin, SESSION_TOKEN_HEADER: self.token}

    async def raw_request(
        self, method: str, target: str, extra_headers: bytes = b""
    ) -> tuple[int, bytes]:
        """Send one request byte for byte, for paths and headers the client would clean up.

        Returns:
            The status code and the body (read until the server closes).
        """
        reader, writer = await asyncio.open_connection("127.0.0.1", self.client.port)
        head = (
            f"{method} {target} HTTP/1.1\r\nHost: 127.0.0.1:{self.client.port}\r\n"
            "Connection: close\r\nContent-Length: 0\r\n"
        )
        writer.write(head.encode("latin-1") + extra_headers + b"\r\n")
        raw = await asyncio.wait_for(reader.read(), 2)
        writer.close()
        await writer.wait_closed()
        status_line, _, rest = raw.partition(b"\r\n")
        return int(status_line.split()[1]), rest.partition(b"\r\n\r\n")[2]


def _ranking_copy(folder: Path) -> Path:
    """A copy of the real ranking table under `folder`, so no test edits the tracked one."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "model-ranking.md"
    target.write_bytes(MODEL_RANKING_PATH.read_bytes())
    return target


def tmp_model_files(folder: Path) -> ModelFiles:
    """The model strip's files under `folder`, never the repo's real settings."""
    return ModelFiles(
        settings=folder / "settings.local.json",
        backup=folder / "settings.local.bak.json",
        lock=folder / "models.lock",
        ceiling=folder / "model-ceiling.json",
        choices=folder / "model-settings.json",
        ranking=_ranking_copy(folder),
    )


def fake_post_tools(calls: list[tuple[str, ...]] | None = None) -> PostStepTools:
    """Post-step tools that run nothing: each command, voice or console restart is
    recorded in `calls` (when given) and succeeds; voice reads as running."""
    record = calls if calls is not None else []

    def run_command(argv: list[str], cwd: Path, log: Any) -> int:
        record.append(("run", cwd.name, *argv))
        return 0

    return PostStepTools(
        run_command=run_command,
        is_voice_running=lambda: True,
        restart_voice=lambda: record.append(("voice",)),
        restart_console=lambda sync: record.append(("console", str(sync))),
        setup_prefix=["setup"],
    )


def tmp_health_paths(folder: Path) -> HealthPaths:
    """Every file the health checks read, under `folder`: never the real .state or settings."""
    return HealthPaths(
        state_dir=folder,
        web_dist_dir=folder / "dist",
        edge_path=folder / "msedge.exe",
        whiteboard_dir=folder / "whiteboard",
        tool_root=folder / "console",
        # tcpmux, a port nothing on a Windows PC listens on: the port row reads "free".
        default_port=1,
    )


@pytest_asyncio.fixture
async def console(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[Console]:
    # Never the repo's real .env: with no file there, the chat marker names "the owner".
    monkeypatch.setattr(messages, "ENV_FILE_PATH", tmp_path / ".env")
    status = FakeStatus()
    # Not listening yet: the first send "starts" it, as the real console does.
    daemon = FakeDaemon(tmp_path)
    daemon_client = DaemonClient(tmp_path, daemon.port, daemon.spawn)
    presence = ViewerPresence(lambda present: daemon_client.call("viewers", {"present": present}))
    events = EventHub(tmp_path / "history.jsonl", presence.listeners_changed)
    dispatcher = Dispatcher(events, MainChat(daemon_client).send)
    # Not running: the shared fixture's pages get an empty live view; bridge tests run their own.
    bridge = AgentBridge(daemon_client, events, dispatcher.fail_dropped, presence)
    tools = FakeTools()
    auth = SessionAuth()
    token = auth.log_in(auth.issue_login_key())
    assert token is not None
    async with aiohttp.ClientSession() as session:
        services = Services(
            events,
            auth,
            status,
            dispatcher,
            ActionRunner(events, tmp_path, status, tools.as_tools()),
            LOCAL_KEY,
            TasksFeed(events, tmp_path / "tasks.json", tmp_path / "usage.json"),
            DeviceReader(session, tmp_path / "whiteboard", tmp_path / "profile"),
            session,
            tmp_path / "whiteboard",
            BriefPaths(tmp_path / "brief", tmp_path / "sleep-state.json"),
            tmp_model_files(tmp_path / "models"),
            SetupRunner([sys.executable, str(FAKE_SETUP_CLI)], tmp_path),
            tmp_health_paths(tmp_path),
            # No .signal-edition in tmp_path, so the update routes 404.
            UpdateService(tmp_path, tmp_path / "update.json", fake_post_tools()),
            daemon_client,
            bridge,
            tmp_path / "appearance.json",
            # Never the real rooms daemon's folder.
            make_rooms_service(session, tmp_path / "rooms-daemon", tmp_path, events.publish),
            DesktopKey(tmp_path),
            tmp_path,
        )
        app = build_app(services, tmp_path / "dist")
        async with TestClient(TestServer(app, host="127.0.0.1")) as client:
            yield Console(client, services, status, tmp_path, daemon, token, tools, presence)
    await status_cache_for(services.setup).aclose()
    await daemon.stop()
