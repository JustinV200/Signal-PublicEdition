"""AgentTasksMirror copies the daemon's tasks into tasks.json and rides out a down daemon."""

import asyncio
from datetime import datetime

import pytest
from signal_tasks import TaskChange, mirror_source, read_tasks, set_task

from signal_console.agents.client import DaemonError
from signal_console.server import agent_tasks
from signal_console.server.agent_tasks import AgentTasksMirror

_TASK = {"id": "m1", "name": "Manager", "pct": 30, "status": "building", "next": "x",
         "you": "", "updatedAt": "2026-12-15T10:00:00+00:00"}  # fmt: skip


class _Daemon:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    async def call(self, op, args=None):
        self.calls.append((op, args))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


async def test_poll_mirrors_manager_tasks_and_a_daemon_error_keeps_them(tmp_path):
    path = tmp_path / "tasks.json"
    set_task(path, "chamber-1", TaskChange(name="Chamber"), _now())
    daemon = _Daemon({"active": [_TASK], "queued": [], "done": []})
    mirror = AgentTasksMirror(daemon, path)

    await mirror.poll_once()
    assert {t.id for t in read_tasks(path).tasks} == {"chamber-1", "m1"}

    daemon.reply = DaemonError("down")
    with pytest.raises(DaemonError):  # run() logs this and keeps looping
        await mirror.poll_once()
    assert {t.id for t in read_tasks(path).tasks} == {"chamber-1", "m1"}
    # One `tasks` call a poll, no `tree`, and no `sender`: the rows carry their own marks.
    assert daemon.calls == [("tasks", None), ("tasks", None)]


async def test_the_file_holds_no_text_of_a_marked_agent_and_no_row_with_an_odd_id(tmp_path):
    path = tmp_path / "tasks.json"
    marks = {"m1": None, "m2": {"cause": "unknown_history"}, "m3": {"cause": "room_text"}}
    active = [{**_TASK, "id": i, "room_mark": mark, "next": "text"} for i, mark in marks.items()]
    # The store would take a dot in an id; an agent id has none.
    active.append({**_TASK, "id": "not.an-agent"})
    await AgentTasksMirror(_Daemon({"active": active}), path).poll_once()

    assert {t.id: t.next for t in read_tasks(path).tasks} == {"m1": "text", "m2": "text", "m3": ""}


async def test_a_start_drops_stored_rows_and_a_later_failed_poll_keeps_its_own(
    tmp_path, monkeypatch
):
    path = tmp_path / "tasks.json"
    # What an older console could have stored (no look at the mark), a hand-set row, and
    # another source's done row.
    mirror_source(path, "agents", [{**_TASK, "id": "old", "next": "ROOMTEXT"}], _now())
    set_task(path, "by-hand", TaskChange(name="Hand"), _now())
    other = {**_TASK, "id": "other", "status": "done", "updated_at": _now().isoformat()}
    mirror_source(path, "other", [other], _now())
    # A failed first poll, a good one, a failed one, then the loop is stopped.
    replies = [DaemonError("x"), {"active": [_TASK]}, DaemonError("x"), asyncio.CancelledError()]
    stored = []  # the file's ids as each poll begins

    class _Script:
        async def call(self, op, args=None):
            stored.append({t.id for t in read_tasks(path).tasks})
            reply = replies.pop(0)
            if isinstance(reply, BaseException):
                raise reply
            return reply

    monkeypatch.setattr(agent_tasks, "POLL_S", 0)
    with pytest.raises(asyncio.CancelledError):
        await AgentTasksMirror(_Script(), path).run()

    assert stored == [{"other"}, {"other"}, {"other", "m1"}, {"other", "m1"}]


def _now():
    return datetime.now().astimezone()
