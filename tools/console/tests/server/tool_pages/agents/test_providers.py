"""The three providers: the sessions details, the chamber's runs and the usage diffs."""

import json
from datetime import datetime, timedelta

import pytest
from fakes.chamber_cli_kit import ChamberCli

from signal_console.server.tool_pages import (
    ActivityLog,
    ProviderContext,
    ToolActivity,
    ToolReadError,
)
from signal_console.server.tool_pages.agents import _usage_guard as usage_guard
from signal_console.server.tool_pages.agents import analysis_chamber, usage
from signal_console.server.tool_pages.agents.sessions import SessionsProvider
from signal_console.setup_cli import SetupRunner

NOW = datetime(2026, 12, 15, 12, 0).astimezone()


@pytest.fixture(autouse=True)
def no_real_usage_check(monkeypatch):
    """The usage view asks `usage check`; never spawn the real tool in these tests."""

    async def refuse(*_args, **_kwargs):
        raise ToolReadError("no usage tool in tests")

    monkeypatch.setattr(usage_guard, "run_tool_cli", refuse)


@pytest.fixture
def ctx(tmp_path, console) -> ProviderContext:
    """A context on the fake daemon, a throwaway activity folder and a fixed clock."""
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=console.services.daemon,
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "tool"),
        now=lambda: NOW,
    )


def _rows(ctx_folder) -> list[str]:
    path = ctx_folder / "activity" / "tool.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    return [json.loads(line)["text"] for line in lines]


async def test_sessions_view_maps_tree_details(ctx, console):
    manager = {
        "id": "m-1",
        "worktree": "C:\\code\\Signal\\.claude\\worktrees\\m2-u06",
        "next_step": "write tests",
        "pending_approval": "Bash",
        "updated_at": "12:00",
    }
    console.daemon.tree = {"main": {"id": "main-id"}, "managers": [manager]}

    view = await SessionsProvider().view(ctx)

    assert view["agents"]["m-1"] == {
        "worktree": manager["worktree"],
        "worktree_folder": "m2-u06",
        "next_step": "write tests",
        "pending_approval": "Bash",
        "updated_at": "12:00",
    }
    assert view["agents"]["main-id"]["worktree"] is None
    console.daemon.op_errors["tree"] = "boom"
    with pytest.raises(ToolReadError, match="isn't answering") as error:
        await SessionsProvider().view(ctx)
    assert "restarts it" in error.value.fix


async def test_chamber_view_sorts_and_reads_status_only_for_failed_runs(ctx, tmp_path, monkeypatch):
    chamber = ChamberCli(monkeypatch, tmp_path)
    chamber.canned(
        "list",
        {
            "runs": [
                {
                    "run_id": "old-1",
                    "status": "done",
                    "updated_at": "2026-12-14",
                    "phase": "report",
                },
                {
                    "run_id": "new-2",
                    "status": "failed",
                    "updated_at": "2026-12-15",
                    "phase": "collect",
                },
            ]
        },
    )
    chamber.canned("status", {"run_id": "new-2", "last_error": "kit crashed"})
    provider = analysis_chamber.ChamberProvider()

    first = await provider.view(ctx)
    await provider.view(ctx)

    assert [run["run_id"] for run in first["runs"]] == ["new-2", "old-1"]
    assert [run["last_error"] for run in first["runs"]] == ["kit crashed", None]
    assert chamber.calls("status") == [["status", "new-2"]]  # once across two reads


async def test_chamber_list_failure_uses_the_check_words(ctx, tmp_path, monkeypatch):
    chamber = ChamberCli(monkeypatch, tmp_path)
    chamber.canned("list", exit_code=1, stderr="analysis-chamber: daemon not running")
    chamber.canned(
        "check",
        {"words": "installed, daemon not running", "fix": "start it", "command": "uv run serve"},
        exit_code=1,
    )

    with pytest.raises(ToolReadError) as error:
        await analysis_chamber.ChamberProvider().view(ctx)

    assert (error.value.words, error.value.fix, error.value.command) == (
        "installed, daemon not running",
        "start it",
        "uv run serve",
    )


async def test_usage_records_a_window_change_after_the_baseline(ctx, tmp_path, monkeypatch):
    path = tmp_path / "usage.json"
    monkeypatch.setattr(usage, "USAGE_FILE_PATH", path)

    def write(pct, resets_in_hours=3):
        window = {
            "used_pct": pct,
            "resets_at": (NOW + timedelta(hours=resets_in_hours)).isoformat(),
        }
        path.write_text(json.dumps({"five_hour": window}), encoding="utf-8")

    provider = usage.UsageProvider()
    write(38.2)
    await provider.view(ctx)  # the baseline writes nothing
    write(41.6)
    view = await provider.view(ctx)
    write(5.0, resets_in_hours=5)
    await provider.view(ctx)
    path.write_text("{not json", encoding="utf-8")  # mid-write: the last good view is served

    assert (await provider.view(ctx))["five_hour"]["used_pct"] == 5.0
    assert view["five_hour"]["used_pct"] == 41.6
    assert _rows(tmp_path) == [
        "5-hour window 38% \u2192 42%",
        "reading reset: 5-hour window started over",
    ]


async def test_usage_advanced_lists_sessions_before_any_view(ctx, tmp_path, monkeypatch):
    path = tmp_path / "usage.json"
    monkeypatch.setattr(usage, "USAGE_FILE_PATH", path)
    fresh = (NOW - timedelta(minutes=5)).isoformat()
    state = {"sessions": {"s-1": {"agents": [{"seen_at": fresh}], "updated_at": fresh}}}
    path.write_text(json.dumps(state), encoding="utf-8")

    seen = (await usage.UsageProvider().advanced(ctx))["sessions"]  # `view` never ran

    assert [row["id"] for row in seen] == ["s-1"]


async def test_chamber_move_row_has_no_percent_for_a_queued_run(ctx, tmp_path, monkeypatch):
    chamber = ChamberCli(monkeypatch, tmp_path)
    row = {"run_id": "r-1", "status": "queued", "phase": "plan", "percent": None}
    chamber.canned("list", {"runs": [{**row, "updated_at": "1"}]})
    provider = analysis_chamber.ChamberProvider()
    await provider.view(ctx)  # the baseline
    chamber.canned("list", {"runs": [{**row, "phase": "collect", "updated_at": "2"}]})

    await provider.view(ctx)

    assert _rows(tmp_path) == ["run r-1 moved to collect"]
