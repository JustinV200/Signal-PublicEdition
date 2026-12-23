"""derive_tasks: the Tasks page data from the agent tree, plus report_progress over IPC."""

from pathlib import Path
from typing import Any

import pytest

from claude_sessions.daemon.tasks import derive_tasks
from claude_sessions.ipc import ProtocolError

pytestmark = pytest.mark.asyncio


def _node(**fields: Any) -> dict[str, Any]:
    node = {
        "id": "s-1",
        "name": "Fix login",
        "state": "working",
        "pending_approval": None,
        "error": None,
        "progress_pct": None,
        "next_step": None,
        "current_task": None,
        "updated_at": "2026-12-01 10:00:00",
        "needs_owner_at": None,
        "room_mark": None,
        "name_is_room_text": False,
    }
    return {**node, **fields}


@pytest.mark.parametrize(
    ("fields", "status", "pct", "next_text"),
    [
        ({}, "building", 0, ""),
        ({"progress_pct": 40, "next_step": "port tests"}, "building", 40, "port tests"),
        ({"state": "idle", "progress_pct": 60, "current_task": "review"}, "review", 60, "review"),
        ({"state": "stopped"}, "queued", 0, ""),
        ({"state": "idle", "progress_pct": 100}, "done", 100, ""),
        # Throttled mode holds its next turn: never review, done or an error.
        ({"state": "idle", "waits_turn": True}, "queued", 0, ""),
        ({"state": "idle", "progress_pct": 100, "waits_turn": True}, "queued", 100, ""),
        ({"state": "error", "error": "turn failed", "waits_turn": True}, "queued", 0, ""),
        (
            {"state": "idle", "waits_turn": True, "needs_owner_at": "2026-12-01 09:00:00"},
            "needs_you",
            0,
            "",
        ),
        ({"state": "awaiting_permission", "pending_approval": "git push"}, "needs_you", 0, ""),
        ({"state": "asking"}, "needs_you", 0, ""),
        ({"state": "error", "error": "CLI died"}, "needs_you", 0, ""),
        ({"state": "idle", "needs_owner_at": "2026-12-01 09:00:00"}, "needs_you", 0, ""),
        (
            {"state": "idle", "progress_pct": 100, "needs_owner_at": "2026-12-01 09:00:00"},
            "needs_you",
            100,
            "",
        ),
        ({"state": "stopped", "needs_owner_at": "2026-12-01 09:00:00"}, "needs_you", 0, ""),
    ],
)
async def test_a_manager_becomes_one_task(fields, status, pct, next_text) -> None:
    task = _only_task(derive_tasks({"main": None, "managers": [_node(**fields)]}))
    assert (task["status"], task["pct"], task["next"]) == (status, pct, next_text)
    assert (
        task["number"]
        == {"building": 2, "review": 1, "queued": 4, "done": 5, "needs_you": 3}[status]
    )
    # The console refuses a needs_you task that doesn't say what to do.
    assert bool(task["you"]) == (status == "needs_you")
    assert (task["room_mark"], task["name_is_room_text"]) == (None, False)


async def test_groups_sort_and_sum_like_the_console() -> None:
    managers = [
        _node(id="s-a", progress_pct=20),
        _node(id="s-b", progress_pct=80),
        _node(id="s-c", state="stopped"),
        _node(id="s-d", progress_pct=100, updated_at="2026-12-02 10:00:00"),
        _node(id="s-e", progress_pct=100, state="idle", updated_at="2026-12-03 10:00:00"),
        _node(id="s-f", state="awaiting_permission", pending_approval="rm x"),
    ]

    payload = derive_tasks({"main": {"id": "s-main"}, "managers": managers})

    assert [t["id"] for t in payload["active"]] == ["s-b", "s-a", "s-f"]
    assert [t["id"] for t in payload["queued"]] == ["s-c"]
    assert [t["id"] for t in payload["done"]] == ["s-e", "s-d"]
    assert (payload["needsYou"], payload["overallPct"]) == (1, 25)  # (80+20+0+0) / 4
    assert derive_tasks({"main": None, "managers": []})["overallPct"] is None


async def test_a_node_without_a_mark_is_not_read_as_unmarked() -> None:
    node = _node()
    del node["room_mark"]
    with pytest.raises(KeyError):
        derive_tasks({"main": None, "managers": [node]})


async def test_report_progress_shows_in_tasks_and_persists(daemon, repo: Path) -> None:
    await daemon.call("ensure_main", repo=str(repo))
    manager = await daemon.call("create_manager", repo=str(repo), prompt="a", name="Fix login")
    await daemon.wait_for_state(manager["id"], "idle")

    await daemon.call("report_progress", id=manager["id"], pct=55, next="write tests")

    payload = await daemon.call("tasks")
    task = _only_task(payload)
    assert (task["name"], task["pct"], task["next"]) == ("Fix login", 55, "write tests")
    status = await daemon.call("status", id=manager["id"])
    assert (status["progress_pct"], status["next_step"]) == (55, "write tests")
    for bad in ({"pct": 101}, {"pct": 5, "next": "two\nlines"}):
        with pytest.raises(ProtocolError):
            await daemon.call("report_progress", id=manager["id"], **bad)


def _only_task(payload: dict[str, Any]) -> dict[str, Any]:
    (task,) = [*payload["active"], *payload["queued"], *payload["done"]]
    return task
