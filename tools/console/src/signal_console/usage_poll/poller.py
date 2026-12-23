"""The background timer that keeps usage readings fresh (started with the console server)."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from signal_console.server.tool_pages.frame import (
    CliResult,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)

POLL_EVERY_S = 300.0
# The tool's own `claude /usage` call gives up at 60 s; this covers uv's start-up too.
POLL_TIMEOUT_S = 90.0

log = logging.getLogger(__name__)
RunTool = Callable[..., Awaitable[CliResult]]


async def poll_once(run: RunTool = run_tool_cli) -> str | None:
    """Run `usage poll` once at low priority; None when it worked, else why it didn't.

    The tool throttles itself to its `poll_minutes`, so a run it skips still exits 0.
    """
    try:
        result = await run(
            tool_argv("usage", "usage", "poll"), timeout_s=POLL_TIMEOUT_S, is_background=True
        )
    except ToolReadError as error:
        return str(error)
    if result.code == 0:
        return None
    return last_line(result.stderr) or last_line(result.stdout) or f"exited with {result.code}"


async def run_usage_poller(every_s: float = POLL_EVERY_S, run: RunTool = run_tool_cli) -> None:
    """Poll now and then every `every_s` seconds, until cancelled.

    One process at a time: a poll is awaited before the next wait starts, so a slow one
    can never overlap the next. A failure is logged when it changes, not on every tick.
    """
    last_problem: str | None = None
    while True:
        try:
            problem = await poll_once(run)
        except Exception:  # one bad tick must not end the console's gather
            log.exception("usage poll tick failed")
            problem = None
        if problem and problem != last_problem:
            log.warning("usage poll failed: %s", problem)
        last_problem = problem
        await asyncio.sleep(every_s)
