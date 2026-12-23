"""The Scheduler provider: all four sources, one failing source, and the rules around them."""

import json
from datetime import datetime
from types import SimpleNamespace

import pytest
from fakes.scheduler_cli_kit import SchedulerCli

from signal_console.server.tool_pages import ActivityLog, ProviderContext, ToolActivity
from signal_console.server.tool_pages.schedule import _sources, scheduler
from signal_console.server.tool_pages.schedule.scheduler import SchedulerProvider
from signal_console.setup_cli import SetupRunner
from signal_console.tool_switches import SetupFailed

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
ITEM = {
    "id": "s-00000001",
    "name": "Morning brief",
    "owner": "owner",
    "created_by": "page",
    "paused": False,
    "trigger": {"kind": "time"},
    "action": {"kind": "prompt_main"},
    "trigger_words": "Every day at 8:00 AM",
    "checked": None,
    "next_run": "2026-12-16T08:00:00-05:00",
    "last_run": None,
    "ended": None,
}
WAKE = {"id": "wake", "name": "Wake sleep mode", "next_run": "2026-12-16T07:00:00-05:00"}
ROW = {"id": "x", "state": "active", "active": True}
RAN = {"at": "2026-12-16T08:00:03-05:00", "result": "ran", "reason": "sent to Main", "link": None}


class Setup:
    """A stand-in for setup's status cache: rows, tasks, or a failure."""

    def __init__(self, rows=(), tasks=(), fails=False) -> None:
        self.snapshot_value = SimpleNamespace(
            rows=list(rows), autostart=list(tasks), autostart_error=None
        )
        self.fails = fails
        self.is_refreshing = True  # the page's 60 s nudge then stays quiet

    def peek(self):
        return self.snapshot_value

    async def snapshot(self):
        if self.fails:
            raise SetupFailed("setup status failed")
        return self.snapshot_value


@pytest.fixture
def cli(console, monkeypatch) -> SchedulerCli:
    cli = SchedulerCli(monkeypatch, console.state_dir / "sched")
    cli.canned("list", {"ok": True, "items": [ITEM]})
    cli.canned("check", {"words": "daemon running"})
    cli.canned(
        "commands-list", {"ok": True, "commands": {}, "state": "approved", "approved_at": None}
    )
    cli.canned("sleepmode-schedules", {"schedules": [WAKE]})
    cli.canned("trading-desk-schedules", {"schedules": []})
    console.daemon.results["list_waits"] = {"waits": []}
    return cli


def use_setup(monkeypatch, setup: Setup) -> None:
    monkeypatch.setattr(_sources, "status_cache_for", lambda runner: setup)
    monkeypatch.setattr(scheduler, "status_cache_for", lambda runner: setup)


@pytest.fixture
def ctx(tmp_path, console) -> ProviderContext:
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=console.services.daemon,
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "scheduler"),
        now=lambda: NOW,
    )


def activity(tmp_path) -> list[str]:
    path = tmp_path / "activity" / "scheduler.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [f"{row['kind']}: {row['text']}" for row in map(json.loads, lines)]


async def test_view_merges_every_source_and_one_failing_cli_is_one_error_row(
    ctx, console, cli, monkeypatch
):
    use_setup(
        monkeypatch,
        Setup(
            [{**ROW, "id": "sleepmode"}, {**ROW, "id": "trading-desk"}],
            [
                {
                    "tool": "rcs",
                    "task": "Signal rcs",
                    "trigger": "logon",
                    "state": "on",
                    "running": True,
                }
            ],
        ),
    )
    console.daemon.results["list_waits"] = {
        "waits": [
            {
                "id": "w-0a1b2c3d",
                "agent": "m-1",
                "what": "PR",
                "since": "2026-12-15 13:40:00",
                "next_check": None,
                "item_id": "s-00000009",
            }
        ]
    }
    cli.canned("trading-desk-schedules", exit_code=1, stderr="trading-desk: daemon socket refused")

    view = await SchedulerProvider().view(ctx)

    keys = [row["key"] for row in view["rows"]]
    assert {"scheduler:s-00000001", "tool:sleepmode:wake", "wait:w-0a1b2c3d", "setup:rcs"} <= set(
        keys
    )
    error = next(row for row in view["rows"] if row["kind"] == "error")
    assert error["error"] == "Trading desk couldn't be read: daemon socket refused"
    assert view["failed_sources"] == ["trading-desk"]
    assert view["check"] == {"ok": True, "words": "daemon running", "fix": None, "command": None}
    assert "tok-123" not in json.dumps(view)
    assert all(
        call["token"] is None
        for key in ("list", "check", "commands-list")
        for call in cli.calls(key)
    )


@pytest.mark.parametrize(
    ("setup", "calls"),
    [
        (Setup([{**ROW, "id": "sleepmode", "state": "not_set_up"}]), 0),
        (Setup([{**ROW, "id": "sleepmode", "active": False}]), 0),
        (Setup([{**ROW, "id": "sleepmode"}]), 1),
        (Setup(fails=True), 1),
    ],
    ids=["not-set-up", "inactive", "active", "setup-unreadable"],
)
async def test_contract_tools_read_only_when_set_up_and_active(ctx, cli, monkeypatch, setup, calls):
    use_setup(monkeypatch, setup)

    await SchedulerProvider().view(ctx)

    assert len(cli.calls("sleepmode-schedules")) == calls


async def test_a_tool_with_no_pyproject_lists_no_rows_and_no_error(ctx, cli, monkeypatch, tmp_path):
    use_setup(monkeypatch, Setup([{**ROW, "id": "sleepmode"}]))
    monkeypatch.setattr(_sources, "REPO_ROOT", tmp_path)

    view = await SchedulerProvider().view(ctx)

    assert cli.calls("sleepmode-schedules") == []
    assert view["failed_sources"] == []
    assert not any(row["key"].startswith("tool:") for row in view["rows"])


async def test_view_records_new_runs_after_the_baseline(ctx, cli, monkeypatch, tmp_path):
    use_setup(monkeypatch, Setup())
    provider = SchedulerProvider()
    await provider.view(ctx)
    assert activity(tmp_path) == []

    cli.canned("list", {"ok": True, "items": [{**ITEM, "last_run": RAN}]})
    await provider.view(ctx)
    await provider.view(ctx)
    # A failed list must not reset the baseline: the next good read adds no rows.
    cli.canned("list", exit_code=2, stderr="boom")
    await provider.view(ctx)
    cli.canned("list", {"ok": True, "items": [{**ITEM, "last_run": RAN}]}, exit_code=0)
    await provider.view(ctx)

    assert activity(tmp_path) == ["ran: Morning brief: sent to Main"]


async def test_a_v2_tool_reply_makes_its_rows_removable_and_a_v1_reply_does_not(
    ctx, cli, monkeypatch
):
    use_setup(monkeypatch, Setup([{**ROW, "id": "sleepmode"}]))
    cli.canned("sleepmode-schedules", {"version": 2, "schedules": [{**WAKE, "can_remove": True}]})
    v2 = await SchedulerProvider().view(ctx)
    cli.canned("sleepmode-schedules", {"schedules": [{**WAKE, "can_remove": True}]})
    v1 = await SchedulerProvider().view(ctx)

    def wake(view):
        return next(row for row in view["rows"] if row["key"] == "tool:sleepmode:wake")

    assert wake(v2)["can_remove"] is True
    assert wake(v1)["can_remove"] is False
    assert "doesn't offer this yet" in wake(v1)["why_not"]["remove"]
