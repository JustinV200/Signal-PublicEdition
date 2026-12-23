"""run_tool_cli: a cancelled or timed-out run leaves no child process behind."""

import asyncio
import contextlib
import sys

import psutil
import pytest

from signal_console.server.tool_pages.frame import ToolReadError, tool_cli

# A program that starts a child of its own (as `uv run` does), records its pid and waits.
PARENT_CODE = """
import subprocess, sys, time
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
open(sys.argv[1], "w").write(str(child.pid))
time.sleep(30)
"""


def _is_running(pid):
    try:
        return psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return False


@pytest.mark.skipif(sys.platform == "win32", reason="Windows kills only the started process")
async def test_a_timed_out_run_that_ends_its_group_takes_the_grandchild_too(tmp_path):
    pid_file = tmp_path / "pid"
    argv = [sys.executable, "-c", PARENT_CODE, str(pid_file)]

    with pytest.raises(ToolReadError, match="didn't answer"):
        await asyncio.wait_for(tool_cli.run_tool_cli(argv, timeout_s=3, ends_group=True), 15)

    child = int(pid_file.read_text())
    for _ in range(100):
        if not _is_running(child):
            break
        await asyncio.sleep(0.05)
    assert not _is_running(child)


async def test_cancelling_a_run_kills_the_child(monkeypatch):
    started = []
    real = asyncio.create_subprocess_exec

    async def spy(*args, **kwargs):
        process = await real(*args, **kwargs)
        started.append(process)
        return process

    monkeypatch.setattr(tool_cli.asyncio, "create_subprocess_exec", spy)
    task = asyncio.create_task(
        tool_cli.run_tool_cli([sys.executable, "-c", "import time; time.sleep(60)"])
    )
    while not started:
        await asyncio.sleep(0.01)
    await asyncio.sleep(0.1)
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task

    assert not psutil.pid_exists(started[0].pid)
