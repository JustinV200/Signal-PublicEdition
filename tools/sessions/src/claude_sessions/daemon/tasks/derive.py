"""derive_tasks: the console's Tasks page data, derived from the agent tree (spec 9, plan D3).

One task per manager (adopted sessions count as managers; main and subagents
never do). The shape matches the console's `tasks` payload (console
server/tasks_feed.py): `active`, `queued`, `done`, `needsYou`, `overallPct`.

Status rules, first match wins:
- awaiting a tool approval, or in error with no next turn waiting -> needs_you (and `you` says
  what to do);
- it said it needs the owner (needs_owner_at) -> needs_you, stopped or finished too;
- throttled mode holds its next turn (waits_turn) -> queued, whatever its last turn ended as;
- reported 100% -> done;
- working -> building; idle -> review (a turn finished, waiting on main or the owner);
- stopped -> queued.
"""

import re
from datetime import datetime
from typing import Any

from claude_sessions.text.times import TIME_FORMAT

# Field limits and status numbers mirror packages/tasks (signal_tasks.model); the
# console shows the number with the word, since colour never carries meaning alone.
STATUS_NUMBERS = {"review": 1, "building": 2, "needs_you": 3, "queued": 4, "done": 5}
MAX_NAME_CHARS = 60
MAX_NEXT_CHARS = 140
MAX_YOU_CHARS = 200
DONE_PCT = 100
_CONTROL = re.compile(r"[\x00-\x1f\x7f]+")


def derive_tasks(tree: dict[str, Any]) -> dict[str, Any]:
    """Build the Tasks payload from `tree()`.

    Args:
        tree: {"main": ..., "managers": [agent nodes]} as SessionManager.tree() returns it.

    Returns:
        {"updatedAt", "active", "queued", "done", "needsYou", "overallPct"}. Active tasks
        run most finished first, queued keep tree order, done run newest first.
    """
    # A helper is a step of its manager's job, not a job of its own. A private job's names
    # and words go nowhere.
    tasks = [
        _task(node)
        for node in tree["managers"]
        if node.get("role") != "helper" and not node.get("is_private")
    ]
    active = sorted(
        (task for task in tasks if task["status"] in ("review", "building", "needs_you")),
        key=lambda task: task["pct"],
        reverse=True,
    )
    queued = [task for task in tasks if task["status"] == "queued"]
    done = sorted(
        (task for task in tasks if task["status"] == "done"),
        key=lambda task: task["updatedAt"],
        reverse=True,
    )
    open_tasks = [*active, *queued]
    return {
        "updatedAt": max((task["updatedAt"] for task in tasks), default=""),
        "active": active,
        "queued": queued,
        "done": done,
        "needsYou": sum(1 for task in active if task["status"] == "needs_you"),
        "overallPct": (
            round(sum(task["pct"] for task in open_tasks) / len(open_tasks)) if open_tasks else None
        ),
    }


def _task(node: dict[str, Any]) -> dict[str, Any]:
    """One manager's node as a task."""
    pct = node.get("progress_pct") or 0
    status, you = _status(node, pct)
    return {
        "id": node["id"],
        "name": _line(node["name"], MAX_NAME_CHARS) or node["id"],
        "pct": pct,
        "status": status,
        "number": STATUS_NUMBERS[status],
        "next": _line(node.get("next_step") or node.get("current_task") or "", MAX_NEXT_CHARS),
        "you": you,
        "updatedAt": _iso(node["updated_at"]),
        # Read with [] on purpose: a missing mark must not turn into null, "unmarked".
        "room_mark": node["room_mark"],
        "name_is_room_text": node["name_is_room_text"],
    }


def _status(node: dict[str, Any], pct: int) -> tuple[str, str]:
    """The task's status and, for needs_you, what the owner has to do."""
    if node["pending_approval"]:
        return "needs_you", _line(f"Approve or deny: {node['pending_approval']}", MAX_YOU_CHARS)
    if node["state"] == "asking":
        return "needs_you", "Answer its question"
    waits_turn = node.get("waits_turn") is True
    if node["state"] == "error" and not waits_turn:
        return "needs_you", _line(
            f"Failed, look at it: {node['error'] or 'no reason'}", MAX_YOU_CHARS
        )
    if node.get("needs_owner_at"):
        return "needs_you", "It says it needs you. Open it and answer."
    if waits_turn:
        return "queued", ""
    if pct >= DONE_PCT:
        return "done", ""
    return {"working": "building", "idle": "review"}.get(node["state"], "queued"), ""


def _line(text: str, limit: int) -> str:
    """One line of at most `limit` characters (the console refuses control characters)."""
    return _CONTROL.sub(" ", text).strip()[:limit]


def _iso(local_time: str) -> str:
    """The views' local "YYYY-MM-DD HH:MM:SS" as an ISO time with offset."""
    return datetime.strptime(local_time, TIME_FORMAT).astimezone().isoformat(timespec="seconds")
