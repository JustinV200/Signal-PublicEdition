"""The smoke run's own daemon, and what it reads back (used by room_run_smoke.py).

The real serve() wiring, in this process, on a free port and a temporary state folder. Only
the room runs' background service starts (the others would act on the owner's repo), no
dialog opens and nothing is written to the brief.
"""

import asyncio
import contextlib
import importlib
import json
import os
import re
import shutil
import socket
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from claude_sessions.agents.mcp_servers import main_checkout_for
from claude_sessions.approvals import DialogApprover, FullAutoLog
from claude_sessions.config import REPO_ROOT, daemon_token_file, load_settings
from claude_sessions.config.paths import DEFAULT_DAEMON_PORT
from claude_sessions.daemon.background import room_runs
from claude_sessions.ipc.client import DaemonEndpoint, call_daemon

# Set by the session this may be run from; the daemon's own runs mustn't inherit them.
INHERITED = (
    "CLAUDECODE",
    "CLAUDE_CODE_ENTRYPOINT",
    "CLAUDE_CODE_SSE_PORT",
    "SIGNAL_AGENT_ROLE",
    "SIGNAL_AGENT_ID",
    "SIGNAL_SESSIONS_STUB_AGENT",
    "VIRTUAL_ENV",
)
FINISH_S = 240
# By name: the daemon package exports the function `serve`, which hides the module from `from`.
serve_module = importlib.import_module("claude_sessions.daemon.serve")
TRANSCRIPTS = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"


class Smoke:
    """The running daemon, as the checks use it."""

    def __init__(self, temp: Path, endpoint: DaemonEndpoint, room: str, model: str, max_s: int):
        self.temp, self.endpoint = temp, endpoint
        self.room, self.model, self.max_s = room, model, max_s
        self.folders: dict[str, str] = {}  # run -> its cwd's folder name

    async def call(self, op: str, **args: Any) -> Any:
        """One op on the daemon."""
        return await call_daemon(self.endpoint, op, args)

    def folder(self, name: str) -> Path:
        """A new folder for one check's room."""
        folder = self.temp / name
        folder.mkdir()
        return folder

    async def start(self, lane: str, text: str, **args: Any) -> str:
        """Start a run; its id."""
        run = uuid.uuid4().hex
        args |= {"run": run, "room": self.room, "lane": lane, "text": text}
        # A request with no folder of its own works in one named after the run.
        self.folders[run] = Path(args.get("folder", run)).name
        await self.call("room_run_start", model=self.model, max_s=self.max_s, **args)
        return run

    async def result(self, run: str) -> dict[str, Any]:
        """The run as it stands."""
        return await self.call("room_run_result", run=run, room=self.room)

    async def finished(self, run: str) -> dict[str, Any]:
        """Poll until the run has an outcome."""
        async with asyncio.timeout(FINISH_S):
            while (seen := await self.result(run))["state"] in ("working", "asking"):
                await asyncio.sleep(0.5)
        return seen

    def logged_tools(self, run: str) -> list[str]:
        """The tools room full auto recorded for this run."""
        log = self.temp / "state" / "room_calls.jsonl"
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        return [entry["tool"] for line in lines if (entry := json.loads(line))["run"] == run]

    def tool_calls(self, run: str) -> list[tuple[str, str]]:
        """(tool, its result as text) for every call in the run's transcripts, its subagents'
        included."""
        calls: dict[str, str] = {}
        results: dict[str, str] = {}
        # The CLI names a transcript folder after the cwd, other characters turned into "-".
        pattern = f"*{_slug(self.temp.name)}*-{_slug(self.folders[run])}"
        for folder in TRANSCRIPTS.glob(pattern):
            for path in folder.rglob("*.jsonl"):
                for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
                    _collect(json.loads(line), calls, results)
        return [(name, results.get(call_id, "")) for call_id, name in calls.items()]


def _slug(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", name)


def remove_transcripts(temp_name: str) -> None:
    """Delete the smoke's own transcript folders, which no one needs afterwards."""
    for folder in TRANSCRIPTS.glob(f"*{_slug(temp_name)}*"):
        shutil.rmtree(folder, ignore_errors=True)


def _collect(entry: Any, calls: dict[str, str], results: dict[str, str]) -> None:
    """Fold one transcript line's tool calls and results in."""
    content = (entry.get("message") or {}).get("content") if isinstance(entry, dict) else None
    for block in content if isinstance(content, list) else []:
        if block.get("type") == "tool_use":
            calls[block["id"]] = block["name"]
        elif block.get("type") == "tool_result":
            results[block["tool_use_id"]] = json.dumps(block.get("content"))


async def _deny(title: str, text: str, *, timeout_s: float) -> bool:
    """Stands in for the desktop dialog: nobody is asked."""
    print(f"unexpected approval request: {title}")
    return False


async def _no_brief(argv: list[str]) -> None:
    """The smoke's calls don't belong in the owner's brief."""


def _use_main_usage_tool() -> None:
    """The usage guard stays on. A worktree has no tool venvs, so ask the main checkout's tool."""
    project = (main_checkout_for(REPO_ROOT) or REPO_ROOT) / "tools" / "usage"
    usage = importlib.import_module("claude_sessions.daemon.usage_report.run")
    usage.USAGE_COMMAND = ("uv", "run", "--project", str(project), "--frozen", "--no-sync", "usage")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    assert port != DEFAULT_DAEMON_PORT
    return port


@contextlib.asynccontextmanager
async def serving(temp: Path, room: str, model: str, max_s: int) -> AsyncIterator[Smoke]:
    """A daemon for the checks, shut down (with everything it started) on the way out."""
    for name in INHERITED:
        os.environ.pop(name, None)
    port = _free_port()
    os.environ["SESSIONS_STATE_DIR"] = str(temp / "state")
    os.environ["SESSIONS_DAEMON_PORT"] = str(port)
    os.environ["SESSIONS_HUB_PORT"] = str(_free_port())  # Nobody listens: no voice notes.
    os.environ["SESSIONS_REPO_ROOTS"] = str(temp)
    (temp / "state").mkdir()
    _use_main_usage_tool()
    serve_module.start_services = lambda bus, manager: [room_runs.start(bus, manager)]
    serve_module.DialogApprover = lambda timeout_s: DialogApprover(timeout_s, show_dialog=_deny)
    serve_module.FullAutoLog = lambda: FullAutoLog(_no_brief)
    settings = load_settings()
    server = asyncio.create_task(serve_module.serve(settings))
    token_file = daemon_token_file(settings.state_dir, port)
    async with asyncio.timeout(30):
        while not token_file.exists():
            assert not server.done(), server.exception()
            await asyncio.sleep(0.1)
    endpoint = DaemonEndpoint(settings.daemon_host, port, token_file.read_text().strip())
    try:
        yield Smoke(temp, endpoint, room, model, max_s)
    finally:
        await call_daemon(endpoint, "shutdown")
        await asyncio.wait_for(server, 60)
