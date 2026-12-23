"""The daemon with a fake clock, a fake sessions daemon and fake tool CLIs: firing, the
guards, catch-up and queued runs."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from signal_scheduler.actions import action_runners
from signal_scheduler.actions.prompt_main import MARKER
from signal_scheduler.client import ToolResult
from signal_scheduler.config import Settings
from signal_scheduler.daemon import Daemon, DaemonDeps
from signal_scheduler.history import read_runs
from signal_scheduler.store import ItemStore, queue_run

# Local wall times: the daemon reads triggers in this PC's zone.
START = datetime(2026, 12, 15, 12, 0).astimezone()
EVERY_5 = {"kind": "time", "schedule": "every", "minutes": 5, "start": "2026-12-15T12:00"}
PROMPT = {"kind": "prompt_main", "prompt": "brief me"}


def _daemon(state_dir: Path, sessions, tools, settings: Settings | None = None) -> Daemon:
    deps = DaemonDeps(state_dir, settings or Settings(), sessions, tools, action_runners())
    return Daemon(deps)


def _add(state_dir: Path, trigger: dict, **fields) -> dict:
    item = {"trigger": trigger, "action": PROMPT, "owner": "owner", **fields}
    return ItemStore(state_dir).add(item, "main", START - timedelta(days=3))


def _json(payload: dict) -> ToolResult:
    return ToolResult(0, json.dumps(payload), "")


def _results(state_dir: Path) -> list[tuple[str, str]]:
    return [(run["result"], run["reason"]) for run in read_runs(state_dir)]


def test_a_due_item_sends_main_one_framed_prompt_naming_its_creator(
    tmp_path, sessions, tools
) -> None:
    item = _add(tmp_path, EVERY_5, name="Brief")
    daemon = _daemon(tmp_path, sessions, tools)

    daemon.tick(START + timedelta(minutes=5, seconds=1))
    daemon.tick(START + timedelta(minutes=5, seconds=6))  # same slot: not again

    [prompt] = sessions.prompts()
    assert prompt.startswith(
        f"{MARKER} Schedule {item['id']} fired (Every 5 minutes). "
        'Owner: owner. Made by: main. Name: "Brief".'
    )
    assert prompt.endswith('"brief me"')
    [run] = read_runs(tmp_path)
    assert (run["result"], run["reason"]) == ("ran", "sent to main")
    assert run["link"] == {"kind": "agent", "id": "main-1", "name": "Main"}


_PAUSE = {"verdict": "pause", "code": "over_limit", "reason": "weekly usage is 93% (limit 90%)"}

# (item fields, settings, tool answers, the second slot's skip reason; None: it runs)
GUARDS = {
    "passes": ({}, Settings(), {}, None),
    "item-cap": ({"limits": {"max_runs_per_hour": 1}}, Settings(), {}, "over its cap of 1"),
    "global-cap": ({}, Settings(global_runs_per_hour=1), {}, "the scheduler's cap of 1"),
    "cooldown": ({"cooldown_minutes": 30}, Settings(), {}, "in its 30-minute cooldown"),
    "between": (
        {"conditions": {"between": {"from": "22:00", "to": "07:00"}}},
        Settings(),
        {},
        "outside its hours (22:00 to 07:00)",
    ),
    "sleep": (
        {"limits": {"pause_during_sleep": True}},
        Settings(),
        {"sleepmode status": _json({"asleep": True})},
        "paused during sleep mode",
    ),
    "away": (
        {"conditions": {"only_when_away": True}},
        Settings(),
        {"brief away": _json({"state": "here", "away_mode": False})},
        "it only runs when the owner is away",
    ),
    "sleepmode-down": (
        {"limits": {"pause_during_sleep": True}},
        Settings(),
        {"sleepmode status": ToolResult(1, "", "no such tool")},
        "couldn't check",
    ),
    "usage-pause": (
        {},
        Settings(),
        {"usage check": _json(_PAUSE)},
        "paused by the usage guard: weekly usage is 93% (limit 90%)",
    ),
    # A missing or failing usage tool counts as unknown: agent runs fail closed.
    "usage-cli-fails": (
        {},
        Settings(),
        {"usage check": ToolResult(1, "", "state unreadable")},
        "couldn't ask the usage tool (state unreadable)",
    ),
    # A notify that also hands the event to main wakes main, so it spends usage too.
    "usage-notify-to-main": (
        {"action": {"kind": "notify", "channels": ["brief"], "text": "x", "hand_to_main": True}},
        Settings(),
        {"usage check": _json(_PAUSE)},
        "paused by the usage guard",
    ),
}


@pytest.mark.parametrize(("fields", "settings", "answers", "reason"), GUARDS.values(), ids=GUARDS)
def test_guards_skip_a_run_and_say_why_in_history(
    tmp_path, sessions, tools, fields, settings, answers, reason
) -> None:
    _add(tmp_path, EVERY_5, **fields)
    tools.answers.update(answers)
    daemon = _daemon(tmp_path, sessions, tools, settings)

    daemon.tick(START + timedelta(minutes=5))
    daemon.tick(START + timedelta(minutes=10))

    result, words = _results(tmp_path)[-1]
    if reason is None:
        assert (result, len(sessions.prompts())) == ("ran", 2)
    else:
        assert result == "skipped" and reason in words


@pytest.mark.parametrize(
    ("late", "result", "sends"),
    [(timedelta(hours=2), "ran", 1), (timedelta(days=2), "missed", 0)],
    ids=["two-hours-late-runs-once", "two-days-late-is-missed"],
)
def test_a_slot_missed_while_off_catches_up_only_when_recent(
    tmp_path, sessions, tools, late, result, sends
) -> None:
    _add(tmp_path, {"kind": "time", "schedule": "once", "at": "2026-12-15T12:00"})
    daemon = _daemon(tmp_path, sessions, tools)  # starts after the PC was off

    daemon.tick(START + late)
    daemon.tick(START + late + timedelta(seconds=5))

    assert len(sessions.prompts()) == sends
    assert [entry[0] for entry in _results(tmp_path)] == [result]


def test_a_queued_test_run_runs_once_and_names_who_asked(tmp_path, sessions, tools) -> None:
    unsaved = {"trigger": EVERY_5, "action": PROMPT, "owner": "owner"}
    queue_run(tmp_path, {"item": unsaved, "test": True}, "page", START)
    daemon = _daemon(tmp_path, sessions, tools)

    daemon.tick(START + timedelta(seconds=1))
    daemon.tick(START + timedelta(seconds=6))

    [prompt] = sessions.prompts()
    assert "Made by: page. Run now, asked by page." in prompt
    [run] = read_runs(tmp_path)
    assert run["item_id"].startswith("test:") and run["result"] == "ran"


def test_an_item_done_for_good_logs_its_skip_once(tmp_path, sessions, tools) -> None:
    # Regression (k02 review): an exhausted item logged "skipped" on every slot forever.
    _add(tmp_path, EVERY_5, limits={"max_runs": 1})
    daemon = _daemon(tmp_path, sessions, tools)

    for minutes in (5, 10, 15, 20):
        daemon.tick(START + timedelta(minutes=minutes))

    assert [result for result, _ in _results(tmp_path)] == ["ran", "skipped"]


def test_a_plain_notify_never_asks_the_usage_tool(tmp_path, sessions, tools) -> None:
    # Non-agent runs are unaffected by usage, even when the usage tool is broken.
    _add(tmp_path, EVERY_5, action={"kind": "notify", "channels": ["brief"], "text": "x"})
    tools.answers["usage check"] = ToolResult(1, "", "broken")

    _daemon(tmp_path, sessions, tools).tick(START + timedelta(minutes=5))

    assert [result for result, _ in _results(tmp_path)] == ["ran"]
    assert not [call for call in tools.calls if call[0] == "usage"]
