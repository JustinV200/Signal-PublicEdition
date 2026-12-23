"""The console's background usage poll: one low-priority run, failures in words."""

import asyncio

import pytest

from signal_console.server.tool_pages.frame import CliResult, ToolReadError
from signal_console.usage_poll import poll_once, run_usage_poller


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (CliResult(0, "", ""), None),
        (CliResult(1, "", "usage poll: claude not found\n"), "usage poll: claude not found"),
        (ToolReadError("usage poll didn't answer in 90 s"), "usage poll didn't answer in 90 s"),
    ],
)
async def test_poll_once_runs_the_poll_at_low_priority(answer, problem):
    seen = {}

    async def run(argv, **kwargs):
        seen.update(argv=argv, **kwargs)
        if isinstance(answer, Exception):
            raise answer
        return answer

    assert await poll_once(run) == problem
    assert seen["argv"][-2:] == ["usage", "poll"]
    assert "--force" not in seen["argv"]  # the tool's own throttle stays on
    assert seen["is_background"] is True


async def test_the_timer_never_overlaps_polls():
    active, most, runs = 0, 0, 0

    async def slow(argv, **_kwargs):
        nonlocal active, most, runs
        active, runs = active + 1, runs + 1
        most = max(most, active)
        await asyncio.sleep(0.03)  # longer than the 0.01 s tick
        active -= 1
        return CliResult(0, "", "")

    task = asyncio.create_task(run_usage_poller(every_s=0.01, run=slow))
    await asyncio.sleep(0.2)
    task.cancel()

    assert runs >= 2 and most == 1
