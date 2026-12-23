"""A schedule that fails 3 runs in a row logs one brief heads-up, until a run succeeds."""

import json
from datetime import datetime, timedelta

import pytest

from signal_scheduler.actions import action_runners
from signal_scheduler.client import ToolResult
from signal_scheduler.config import Settings
from signal_scheduler.daemon import Daemon, DaemonDeps
from signal_scheduler.daemon.execute import Job
from signal_scheduler.store import ItemStore, queue_run

START = datetime(2026, 12, 15, 12, 0).astimezone()
NO_PHONE = ToolResult(1, "", "no phone")
SENT = ToolResult(0, "", "")
# No slot falls due in these tests: only Run now runs the item.
ITEM = {
    "trigger": {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"},
    "action": {"kind": "notify", "channels": ["phone"], "text": "hi"},
    "owner": "owner",
}


class Bench:
    """One saved item whose phone notice fails, run by Run now on a daemon over tmp state."""

    def __init__(self, state_dir, sessions, tools) -> None:
        self.state_dir, self.sessions, self.tools = state_dir, sessions, tools
        tools.answers["rcs notify"] = NO_PHONE
        self.item = ItemStore(state_dir).add(ITEM, "page", START - timedelta(days=1))
        self.now = START
        self.restart()

    def restart(self) -> None:
        deps = DaemonDeps(self.state_dir, Settings(), self.sessions, self.tools, action_runners())
        self.daemon = Daemon(deps)

    def run(self, times: int = 1) -> None:
        for _ in range(times):
            self.now += timedelta(minutes=1)
            queue_run(self.state_dir, {"item_id": self.item["id"]}, "page", self.now)
            self.daemon.tick(self.now)

    def heads_ups(self) -> int:
        return sum(call[:2] == ["brief", "log"] for call in self.tools.calls)


def test_one_heads_up_per_run_of_failures_across_a_restart(tmp_path, sessions, tools) -> None:
    bench = Bench(tmp_path, sessions, tools)
    bench.run(2)
    bench.restart()
    assert bench.heads_ups() == 0
    bench.run()
    assert bench.heads_ups() == 1
    bench.run(2)
    assert bench.heads_ups() == 1

    tools.answers["rcs notify"] = SENT
    bench.run()
    tools.answers["rcs notify"] = NO_PHONE
    bench.run(3)
    assert bench.heads_ups() == 2


def test_a_heads_up_the_brief_refused_is_tried_again(tmp_path, sessions, tools) -> None:
    bench = Bench(tmp_path, sessions, tools)
    tools.answers["brief log"] = ToolResult(1, "", "brief is down")
    bench.run(3)
    tools.answers["brief log"] = SENT
    bench.run(2)
    assert bench.heads_ups() == 2  # refused at the third failure, taken at the fourth


def test_a_background_commands_failed_end_counts_once_and_is_kept(
    tmp_path, sessions, tools
) -> None:
    bench = Bench(tmp_path, sessions, tools)
    job = Job(bench.item, bench.item["id"], bench.item["id"])
    bench.daemon.post_event(
        {"type": "run_ended", "job": job, "result": "failed", "words": "exited with code 3"}
    )
    bench.daemon.tick(START)
    bench.restart()

    bench.run()
    assert bench.heads_ups() == 0  # two failures: the background end counted once
    bench.run()
    assert bench.heads_ups() == 1  # ...and was still counted after the restart


@pytest.mark.parametrize(
    ("count", "brief_raises"),
    [("2", False), (None, False), ([], False), (2, True)],
    ids=["text-count", "null-count", "list-count", "brief-runner-raises"],
)
def test_a_counting_error_never_runs_the_job_again(
    tmp_path, sessions, tools, count, brief_raises
) -> None:
    tools.answers["rcs notify"] = NO_PHONE
    item = ItemStore(tmp_path).add(ITEM, "page", START - timedelta(days=1))
    memory = {"items": {item["id"]: {"failures": count}}, "recent": []}
    (tmp_path / "runs.json").write_text(json.dumps(memory), encoding="utf-8")

    def run_tool(tool, args, timeout=None):
        if brief_raises and tool == "brief":
            raise RuntimeError("boom")
        return tools(tool, args, timeout)

    daemon = Daemon(DaemonDeps(tmp_path, Settings(), sessions, run_tool, action_runners()))
    due = datetime(2026, 12, 20, 8, 1).astimezone()  # just past ITEM's one slot
    for seconds in (0, 5, 10):
        daemon.tick(due + timedelta(seconds=seconds))

    assert sum(call[:2] == ["rcs", "notify"] for call in tools.calls) == 1
