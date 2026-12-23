"""One schedule, one answer: a time written through a tool's page or through the Scheduler page
reads the same on both (sched-groups S1b), each console write publishes one `schedules` event,
and the Scheduler view re-reads a stale setup task list in the background."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fakes.schedule_owner import SETUP_SETTINGS, ScheduleOwner, fake_clock

from signal_console.server.tool_pages.schedule import scheduler
from signal_console.server.tool_pages.schedule.scheduler import (
    CONTRACT_TTL_S,
    PROVIDER,
    SETUP_FRESH_S,
    nudge_setup,
)

# tool, first time written, the Scheduler row's times for it, second time written (Scheduler
# page), and the times both reads show after it.
CASES = [
    ("mail-digest", "08:15,19:00", ["08:15", "19:00"], "06:30", ["06:30"]),
    ("whiteboard", "10:00", ["10:00"], "11:45", ["11:45"]),
    ("calendar", "45", ["45min"], "60min", ["60min"]),
    ("sleepmode", "10:15", ["10:15"], "11:30", ["11:30"]),
    ("trading-desk", "09:45", ["09:45"], "11:30", ["11:30"]),
    ("jobhunt", "10:30", ["10:30"], "11:15", ["11:15"]),
]


@pytest.fixture
def owner(sched, monkeypatch):
    """The scheduler CLI, setup and every tool CLI faked, and the contract cache empty."""
    sched.cli.canned("list", {"ok": True, "items": []})
    sched.cli.canned("check", {"words": "daemon running"})
    sched.cli.canned(
        "commands-list", {"ok": True, "commands": {}, "state": "approved", "approved_at": None}
    )
    sched.console.daemon.results["list_waits"] = {"waits": []}
    fake = ScheduleOwner()
    fake.install(monkeypatch, sched.console)
    PROVIDER.invalidate_contracts()
    yield fake
    PROVIDER.invalidate_contracts()


def row_times(rows: list[dict], tool: str) -> list[str]:
    """The times the Scheduler page shows for `tool`'s rows, sorted."""
    times: list[str] = []
    for row in rows:
        when = row.get("when") if row["kind"] == "row" and row["tool"] == tool else None
        if when is None:
            continue
        times += when.get("times") or [when.get("value") or f"{when.get('minutes')}min"]
    return sorted(times)


async def scheduler_times(sched, tool: str) -> list[str]:
    response = await sched.get("/api/tools/scheduler/page?parts=view")
    return row_times((await response.json())["view"]["data"]["rows"], tool)


async def tool_read(sched, owner, tool: str) -> list[str]:
    """What the tool's own read shows: its Settings part, its run-settings or its CLI."""
    if tool in SETUP_SETTINGS:
        response = await sched.get(f"/api/tools/{tool}/page?parts=settings")
        value = (await response.json())["settings"]["data"][0]["value"]
        return [f"{value}min"] if tool == "calendar" else sorted(value.split(","))
    if tool == "jobhunt":
        response = await sched.get("/api/tools/jobhunt/run-settings")
        return sorted((await response.json())["schedule"]["times"])
    return owner.schedule_times(tool)


def schedule_events(queue, tool: str) -> int:
    """How many `schedules` events for `tool` are waiting on the queue (drains it)."""
    seen = []
    while not queue.empty():
        seen.append(queue.get_nowait())
    return sum(1 for name, data in seen if name == "schedules" and data["tool"] == tool)


async def write_through_tool(sched, owner, tool, text, clock):
    """The first write: a tool page's save, or an outside write for a tool with no such page."""
    if tool in SETUP_SETTINGS:
        body = {"values": {SETUP_SETTINGS[tool][0]: text}}
        assert (await sched.post(f"/api/tools/{tool}/settings", body)).status == 200
    elif tool == "jobhunt":
        body = {"schedule": {"times": [text]}}
        assert (await sched.post("/api/tools/jobhunt/run-settings", body)).status == 200
    else:  # an agent or a terminal wrote it: no event, so only the cache's age shows it
        (schedule_id,) = owner.contract[tool]
        owner._set_time(tool, schedule_id, text)
        clock.now += CONTRACT_TTL_S + 1


@pytest.mark.parametrize(("tool", "text", "shown", "second", "after"), CASES)
async def test_a_schedule_edit_reads_the_same_both_ways(
    sched, owner, monkeypatch, tool, text, shown, second, after
):
    clock = fake_clock()
    monkeypatch.setattr(scheduler, "time", clock)
    queue = sched.console.services.events.subscribe()
    await scheduler_times(sched, tool)  # primes the caches

    await write_through_tool(sched, owner, tool, text, clock)
    assert await scheduler_times(sched, tool) == shown
    is_outside = tool in ("sleepmode", "trading-desk")
    assert schedule_events(queue, tool) == (0 if is_outside else 1)

    body = {"tool": tool, "when": second}
    if tool in SETUP_SETTINGS:
        response = await sched.post("/api/scheduler/setup-task/set", body)
    else:
        schedule_id = next(iter(owner.contract[tool]))  # jobhunt's id moves with its time
        response = await sched.post("/api/scheduler/tool-set", {**body, "id": schedule_id})
    assert response.status == 200
    assert await tool_read(sched, owner, tool) == after
    assert await scheduler_times(sched, tool) == after
    assert schedule_events(queue, tool) == 1


class FakeCache:
    """A setup status cache that records `refresh_soon`; `checked_at` is what it holds."""

    def __init__(self, checked_at: str | None) -> None:
        self.held = None if checked_at is None else SimpleNamespace(checked_at=checked_at)
        self.is_refreshing = False
        self.refreshes: list = []

    def peek(self):
        return self.held

    def refresh_soon(self, tools) -> None:
        self.refreshes.append(tools)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("checked_at", "refreshes"),
    [
        ((NOW - timedelta(seconds=SETUP_FRESH_S / 2)).isoformat(), 0),
        ((NOW - timedelta(seconds=SETUP_FRESH_S * 1.5)).isoformat(), 1),
        ("not a time", 1),
        (None, 1),
    ],
    ids=["fresh", "stale", "unparsable", "nothing held"],
)
def test_view_nudges_a_stale_setup_snapshot(checked_at, refreshes):
    cache = FakeCache(checked_at)

    nudge_setup(cache, NOW)

    assert cache.refreshes == [["scheduler"]] * refreshes
