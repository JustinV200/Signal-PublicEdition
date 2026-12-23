"""The usage page's guard line: trimmed `usage check --json`, cached, None on any failure."""

import asyncio
import json

import pytest

from signal_console.server.tool_pages.agents import _usage_guard as usage_guard
from signal_console.server.tool_pages.frame import CliResult, ToolReadError

VERDICT = {
    "verdict": "pause",
    "reason": "No fresh usage reading.",
    "windows": {"five_hour": None},
    "cost_today_usd": 12.34,
    "guard": {"pause_when_unknown": True, "daily_cost_usd": 150, "fresh_minutes": 30},
    "cli_poll": {"polled_at": "t", "error": "boom", "error_at": "t", "note": "It failed."},
}


class FakeRun:
    def __init__(self, result):
        self.result, self.calls = result, []

    async def __call__(self, argv, **_kwargs):
        self.calls.append(argv)
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


async def test_reads_trimmed_and_caches_for_30_seconds(monkeypatch):
    run = FakeRun(CliResult(0, json.dumps(VERDICT), ""))
    monkeypatch.setattr(usage_guard, "run_tool_cli", run)
    now = [0.0]
    reader = usage_guard.GuardReader(lambda: now[0])

    first, second = await asyncio.gather(reader.read(), reader.read())
    assert second == first and len(run.calls) == 1  # concurrent reads share one call
    now[0] = 29
    await reader.read()
    now[0] = 31
    await reader.read()

    assert first is not None and "windows" not in first
    assert (first["verdict"], first["cost_today_usd"]) == ("pause", 12.34)
    assert first["cli_poll"]["note"] == "It failed."
    assert len(run.calls) == 2  # the 29 s read came from the cache
    assert "--refresh" not in run.calls[0]  # the page never starts a poll


@pytest.mark.parametrize(
    "result",
    [
        ToolReadError("slow"),
        CliResult(1, "", "boom"),
        CliResult(0, "not json", ""),
        CliResult(0, "[]", ""),
    ],
)
async def test_any_failure_is_none(monkeypatch, result):
    monkeypatch.setattr(usage_guard, "run_tool_cli", FakeRun(result))
    assert await usage_guard.GuardReader().read() is None
