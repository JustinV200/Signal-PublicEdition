"""Chaining in the daemon: a follower runs when its item's run ends (a background command's
when it exits), a running chain stops after 5 links even if a loop slipped past save, and
an agent event that would wake its own agent is skipped."""

import json
from datetime import datetime, timedelta

import pytest

from signal_scheduler.actions import RunContext, RunOutcome, action_runners
from signal_scheduler.client import ToolResult
from signal_scheduler.config import Settings
from signal_scheduler.daemon import Daemon, DaemonDeps
from signal_scheduler.history import read_runs
from signal_scheduler.store import ItemStore, queue_run

START = datetime(2026, 12, 15, 12, 0).astimezone()
NOTIFY = {"kind": "notify", "channels": ["brief"], "text": "next"}
# No slot falls due in these tests: only Run now and the chain run things.
LATER = {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"}


def _add(state_dir, trigger: dict, action: dict = NOTIFY) -> dict:
    item = {"trigger": trigger, "action": action, "owner": "owner"}
    return ItemStore(state_dir).add(item, "page", START - timedelta(days=1))


def _follows(item: dict, when: str = "finishes") -> dict:
    return {"kind": "item_done", "item": item["id"], "when": when}


def test_a_loop_that_slipped_past_save_stops_after_5_links(tmp_path, sessions, tools) -> None:
    # Added straight to the store, so the save-time loop check never saw it.
    first = _add(tmp_path, LATER)
    second = _add(tmp_path, _follows(first))
    ItemStore(tmp_path).edit(first["id"], {"trigger": _follows(second)}, START, lambda m: m)
    daemon = Daemon(DaemonDeps(tmp_path, Settings(), sessions, tools, action_runners()))
    queue_run(tmp_path, {"item_id": first["id"]}, "page", START)

    daemon.tick(START)

    runs = read_runs(tmp_path)
    assert [run["result"] for run in runs] == ["ran"] * 6 + ["skipped"]
    assert runs[-1]["reason"] == "a running chain stops after 5 links"


def test_a_background_command_chains_when_it_exits(tmp_path, sessions, tools) -> None:
    ended = []

    def command(context: RunContext) -> RunOutcome:
        ended.append(context.report_end)  # the process exits later
        return RunOutcome("started", is_running=True)

    runners = {**action_runners(), "tool_command": command}
    tools.answers = {"brief log": ToolResult(0, "Logged as b-1.\n", "")}
    first = _add(tmp_path, LATER, {"kind": "tool_command", "command": "sync"})
    _add(tmp_path, _follows(first, "fails"))
    daemon = Daemon(DaemonDeps(tmp_path, Settings(), sessions, tools, runners))
    queue_run(tmp_path, {"item_id": first["id"]}, "page", START)

    daemon.tick(START)
    assert [run["reason"] for run in read_runs(tmp_path)] == ["started"]  # no chain yet
    ended[0]("failed", "allowed command sync exited with code 3")
    daemon.tick(START + timedelta(seconds=5))

    runs = read_runs(tmp_path)
    assert [(run["result"], run["reason"]) for run in runs[1:]] == [
        ("failed", "allowed command sync exited with code 3"),
        ("ran", "brief: Logged as b-1."),
    ]


@pytest.mark.parametrize(
    ("watched", "action", "agent", "role"),
    [
        ("main-1", {"kind": "prompt_main", "prompt": "go on"}, "main-1", "main"),
        ("any_manager", {"kind": "message_agent", "agent": "mgr-7"}, "mgr-7", "manager"),
    ],
    ids=["main-by-its-id", "any-manager-messages-the-finisher"],
)
def test_an_agent_event_that_would_wake_its_own_agent_is_skipped(
    tmp_path, sessions, tools, watched, action, agent, role
) -> None:
    # Regression (k06 review r2): the save-time check only sees the trigger's text.
    trigger = {"kind": "agent_finished", "agent": watched}
    item = {"trigger": trigger, "action": action, "owner": f"agent:{agent}"}
    ItemStore(tmp_path).add(item, f"agent:{agent}", START - timedelta(days=1))
    daemon = Daemon(DaemonDeps(tmp_path, Settings(), sessions, tools, action_runners()))
    event = {"type": "agent_finished", "agent": agent, "role": role, "key": "finished:1"}

    daemon.post_event(event)
    daemon.post_event(event)  # the same event again logs nothing more
    daemon.tick(START)

    assert sessions.calls == []
    [run] = read_runs(tmp_path)
    assert run["result"] == "skipped" and "would feed itself" in run["reason"]


@pytest.mark.parametrize(("name", "is_cut"), [("Docs", False), ("x" * 5000, True)])
def test_a_fired_events_runs_keep_the_event(tmp_path, sessions, tools, name, is_cut) -> None:
    trigger = {"kind": "agent_finished", "agent": "any_manager"}
    item = _add(tmp_path, trigger, {"kind": "prompt_main", "prompt": "look"})
    daemon = Daemon(DaemonDeps(tmp_path, Settings(), sessions, tools, action_runners()))
    daemon.post_event(
        {"type": "agent_finished", "agent": "mgr-1", "role": "manager", "name": name}
        | {"state": "done", "key": "k1"}
    )

    daemon.tick(START)

    [run] = read_runs(tmp_path)
    event = run["event"]
    assert event["title"].startswith("Manager ") and event["cut"] is is_cut
    assert len(event["payload"]) <= 4000
    if not is_cut:
        assert json.loads(event["payload"])["name"] == "Docs"
    # A Run now has no fired event, so its record carries none.
    queue_run(tmp_path, {"item_id": item["id"]}, "page", START)
    daemon.tick(START + timedelta(minutes=1))
    assert "event" not in read_runs(tmp_path)[-1]
