"""The job hunt page's two writes: start a run (the scheduled task) and stop the current one.

Starting goes through the task so it gets the task's own settings (user, 3 h limit, no window).
Stopping runs the stop command (commands.py): on Windows stop.ps1 kills the run's children by
PID (never by image name), on Linux systemd stops the run's service; both log the stop. Neither
runs account.ps1 or reads a password.
"""

import asyncio
import re
from typing import Any

from signal_console.server.tool_pages.desk._shared import parse_summary
from signal_console.server.tool_pages.desk.jobhunt.commands import start_argv, stop_argv
from signal_console.server.tool_pages.desk.jobhunt.runs import logs_folder, newest_log
from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
)
from signal_console.tool_switches import SetupFailed, read_setup

TOOL = "jobhunt"
# The task name goes into one PowerShell -Command string, so only plain names pass (no quotes).
TASK_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._()-]{0,99}")
RUN_START_POLL_S = 1.0
RUN_START_WAIT_S = 30.0
START_TIMEOUT_S = 20.0
STOP_TIMEOUT_S = 40.0
EXIT_NO_RUN = 1


class RunRefused(ToolReadError):
    """The run can't start or stop now (the route answers 409)."""


class RunNotStarted(ToolReadError):
    """The task started but no run log appeared in time (the route answers 504)."""


def _refusal(row: dict[str, Any] | None) -> str | None:
    """Why `row` (the task's setup row) can't be started, or None when it can."""
    if row is None or row.get("state") == "missing":
        return "no scheduled task: register it with Run setup again"
    if row.get("state") == "off":
        return "the task is off: turn it on in Settings > Tools"
    return "a run is going" if row.get("running") else None


async def start_run(ctx: ProviderContext) -> str:
    """Start the scheduled task and wait for its new run log.

    Returns:
        The new log's name.

    Raises:
        RunRefused: No task, the task is off, or a run is going.
        RunNotStarted: No log appeared within RUN_START_WAIT_S.
        ToolReadError: The task list or the start command failed.
    """
    try:
        rows = await read_setup(ctx.setup, ["autostart"])
    except SetupFailed as error:
        raise ToolReadError(f"couldn't read the scheduled task: {error}") from error
    row = next((r for r in rows if isinstance(r, dict) and r.get("tool") == TOOL), None)
    refusal = _refusal(row)
    if refusal or row is None:
        raise RunRefused(refusal or "")
    name = str(row.get("name", ""))
    if not TASK_NAME.fullmatch(name):
        raise ToolReadError("the task name isn't one the console will pass to PowerShell")
    before = newest_log(logs_folder(ctx.repo_root))
    result = await run_tool_cli(start_argv(name), timeout_s=START_TIMEOUT_S)
    if result.code != 0:
        raise ToolReadError(f"couldn't start: {last_line(result.stderr) or 'it printed nothing'}")
    return await _wait_for_new_log(ctx, before)


async def _wait_for_new_log(ctx: ProviderContext, before: str | None) -> str:
    """The first run log newer than `before`, polled until RUN_START_WAIT_S passes."""
    loop = asyncio.get_running_loop()
    deadline = loop.time() + RUN_START_WAIT_S
    while True:
        latest = newest_log(logs_folder(ctx.repo_root))
        if latest and (before is None or latest > before):
            return latest
        if loop.time() >= deadline:
            raise RunNotStarted(f"couldn't start: no run log appeared in {RUN_START_WAIT_S:.0f} s")
        await asyncio.sleep(RUN_START_POLL_S)


async def stop_run(ctx: ProviderContext) -> None:
    """Stop the current run with the stop command (commands.py).

    Raises:
        RunRefused: No run is going.
        ToolReadError: The script failed or timed out.
    """
    result = await run_tool_cli(stop_argv(ctx.repo_root), timeout_s=STOP_TIMEOUT_S)
    if result.code == 0:
        return
    summary = parse_summary(result.stdout) or {}
    words = summary.get("words")
    if result.code == EXIT_NO_RUN and isinstance(words, str) and words:
        raise RunRefused(words)
    detail = words or last_line(result.stderr) or last_line(result.stdout)
    raise ToolReadError(f"couldn't stop the run: {detail}")
