"""The setup reads the cache makes: status plus the task list, and the tool list."""

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from signal_console.setup_cli import SetupRunner
from signal_console.setup_snapshot.model import StatusSnapshot
from signal_console.tool_switches import SetupFailed, read_setup

# How many tools' checks run at once: gentle in the background, quicker when someone waits.
BACKGROUND_JOBS = 3
FORCED_JOBS = 6


def status_args(tools: Sequence[str] | None, jobs: int) -> list[str]:
    """`status --json --jobs N`, with `--only a,b` when `tools` names some."""
    only = ["--only", ",".join(tools)] if tools else []
    return ["status", "--json", "--jobs", str(jobs), *only]


async def read_snapshot(
    runner: SetupRunner, tools: Sequence[str] | None, jobs: int
) -> StatusSnapshot:
    """Read status and the task list together; a task list failure only sets its error.

    Raises:
        SetupFailed: `setup status --json` failed or printed no rows.
    """
    status, tasks = await asyncio.gather(
        read_setup(runner, status_args(tools, jobs), is_background=True),
        read_setup(runner, ["autostart"], is_background=True),
        return_exceptions=True,
    )
    if isinstance(status, BaseException):
        raise status
    if not isinstance(status, list):
        raise SetupFailed("setup status didn't print a list")
    error = None
    if isinstance(tasks, SetupFailed):
        error = str(tasks)
    elif isinstance(tasks, BaseException):
        raise tasks
    listed = tasks if isinstance(tasks, list) else []
    return StatusSnapshot(status, listed, error, datetime.now(UTC).isoformat(timespec="seconds"))


async def read_list(runner: SetupRunner) -> list[dict[str, Any]]:
    """`setup list`'s rows.

    Raises:
        SetupFailed: It failed or printed no list.
    """
    rows = await read_setup(runner, ["list"], is_background=True)
    if not isinstance(rows, list):
        raise SetupFailed("setup list didn't print a list")
    return rows
