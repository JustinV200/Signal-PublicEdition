"""UsageReporter: reports coalesce into one process at a time, and a failure is only logged."""

import asyncio
import json
import logging

import pytest

from claude_sessions.daemon.usage_report import UsageReporter


@pytest.mark.asyncio
async def test_reports_coalesce_into_one_run() -> None:
    payloads: list[dict] = []
    release = asyncio.Event()

    async def slow_run(payload: bytes) -> None:
        payloads.append(json.loads(payload))
        await release.wait()

    reporter = UsageReporter(slow_run)
    reporter.add_cost(0.5)
    await asyncio.sleep(0)  # the first run starts and waits on the gate
    reporter.report_windows({"seven_day": (0.5, 100)})
    reporter.report_windows({"seven_day": (0.7, 200), "five_hour": (0.1, 50)})
    reporter.add_cost(0.25)
    reporter.add_cost(0.25)
    release.set()
    await reporter.close()

    assert payloads == [
        {"source": "stream", "cost_usd": 0.5},
        {
            "source": "stream",
            "windows": {
                "seven_day": {"utilization": 0.7, "resets_at": 200},
                "five_hour": {"utilization": 0.1, "resets_at": 50},
            },
            "cost_usd": 0.5,
        },
    ]


@pytest.mark.asyncio
async def test_failed_run_is_logged_not_raised(caplog: pytest.LogCaptureFixture) -> None:
    async def broken(payload: bytes) -> None:
        raise RuntimeError("usage record exited 1: locked")

    reporter = UsageReporter(broken)
    with caplog.at_level(logging.WARNING):
        reporter.add_cost(1.0)
        await reporter.close()

    assert "usage record exited 1: locked" in caplog.text
