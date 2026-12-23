"""A room session's close leaves nothing alive, not even a detached grandchild (real processes).

The "CLI" is a small Python program that starts a detached child and waits. The job object (or,
off Windows, the run marker) must take both.
"""

import asyncio
import os
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import psutil
import pytest
from claude_agent_sdk import ClaudeAgentOptions
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

from claude_sessions.agents.claude.rooms.room_transport import CLOSED_WORDS, RoomTransport
from claude_sessions.processes import RUN_MARKER_ENV, kill_marked, marked_processes

RUN = "a1" * 16
# Stands in for the CLI: it ignores its arguments, starts a detached child and records its pid.
FAKE_CLI = """
    import os, subprocess, sys, time
    if "-v" in sys.argv:
        print("2.1.354")
        raise SystemExit
    # Not DETACHED_PROCESS: under a venv's python.exe (a launcher) that opens a visible window.
    detached = (
        {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
        if os.name == "nt" else {"start_new_session": True}
    )
    sleeper = [sys.executable, "-c", "import time; time.sleep(60)"]
    quiet = dict.fromkeys(("stdin", "stdout", "stderr"), subprocess.DEVNULL)
    child = subprocess.Popen(sleeper, **quiet, **detached)
    with open("pid.txt", "w") as file:
        file.write(str(child.pid))
    time.sleep(60)
"""


class FakeCliTransport(RoomTransport):
    """Runs the fake CLI in place of claude, keeping the real spawn, job and marker."""

    script: Path

    def _build_command(self) -> list[str]:
        return [sys.executable, str(self.script)]


def _transport(folder: Path) -> FakeCliTransport:
    script = folder / "cli.py"
    script.write_text(textwrap.dedent(FAKE_CLI), encoding="utf-8")
    options = ClaudeAgentOptions(
        cwd=str(folder), env={RUN_MARKER_ENV: RUN}, cli_path=sys.executable
    )
    transport = FakeCliTransport(options)
    transport.script = script
    return transport


async def _grandchild(folder: Path) -> int:
    async with asyncio.timeout(20):
        while not ((folder / "pid.txt").exists() and (folder / "pid.txt").read_text()):
            await asyncio.sleep(0.05)
    return int((folder / "pid.txt").read_text())


@pytest.mark.asyncio
async def test_kill_takes_a_detached_grandchild(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK", "1")
    transport = _transport(tmp_path)
    child = None
    try:
        await transport.connect()
        child = await _grandchild(tmp_path)
        cli = transport._process.pid
        assert psutil.pid_exists(child)

        await transport.kill()
        await transport.confirm_dead()

        assert not _is_alive(child) and not _is_alive(cli)
    finally:
        await transport.close()
        kill_marked({RUN})


@pytest.mark.asyncio
async def test_a_close_during_the_start_leaves_nothing(tmp_path: Path) -> None:
    transport = _transport(tmp_path)
    await transport.kill()
    with pytest.raises(RuntimeError, match=CLOSED_WORDS):
        await transport.connect()
    await transport.confirm_dead()
    assert marked_processes({RUN}) == []


@pytest.mark.asyncio
async def test_a_close_that_overtakes_the_spawn_leaves_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The job is already let go by then, so the fresh CLI is killed by itself."""
    monkeypatch.setenv("CLAUDE_AGENT_SDK_SKIP_VERSION_CHECK", "1")
    transport = _transport(tmp_path)
    spawn = SubprocessCLITransport.connect

    async def spawn_then_close(self) -> None:
        await spawn(self)
        await self.kill()
        await self.confirm_dead()

    monkeypatch.setattr(SubprocessCLITransport, "connect", spawn_then_close)
    try:
        with pytest.raises(RuntimeError, match=CLOSED_WORDS):
            await transport.connect()
        async with asyncio.timeout(5):
            while _is_alive(transport._process.pid):
                await asyncio.sleep(0.05)
    finally:
        await transport.close()
        kill_marked({RUN})


def test_marked_processes_are_found_and_killed() -> None:
    """The way runs are killed where there are no job objects."""
    child = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)"],
        env={**os.environ, RUN_MARKER_ENV: RUN},
    )
    try:
        # Its environment can't be read for a moment after it starts.
        deadline = time.monotonic() + 5
        while child.pid not in [process.pid for process in marked_processes({RUN})]:
            assert time.monotonic() < deadline, "the child never showed up as marked"
            time.sleep(0.05)
        assert kill_marked({RUN}) and not marked_processes({RUN})
    finally:
        child.kill()
        child.wait()


def _is_alive(pid: int) -> bool:
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False
