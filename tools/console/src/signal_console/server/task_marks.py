"""What tasks.json may hold of a daemon task: a marked agent's text is held back (U49 P2).

The owner's main agent can look at the whiteboard, which is drawn from tasks.json, so
text a room member may have shaped must not get into it. `agent_tasks.py` passes every
task through `board_row` before mirroring. A mark we can't read counts as marked.
"""

from collections.abc import Mapping
from typing import Any

from signal_tasks import STATUS_NUMBERS

_HELD_BACK_YOU = "Open it on the console."


def is_held_back(task: Mapping[str, Any]) -> bool:
    """Whether the task's agent-written text must stay off the board.

    False only when `room_mark` is there and is None, or an object whose cause is exactly
    "unknown_history" (the kind the daemon doesn't hold back from main either).
    """
    if "room_mark" not in task:
        return True
    mark = task["room_mark"]
    if mark is None:
        return False
    return not (isinstance(mark, dict) and mark.get("cause") == "unknown_history")


def board_row(task: Mapping[str, Any]) -> dict[str, Any]:
    """The task as tasks.json may hold it: allowed keys only, a held-back one without its text.

    `task` is one row of the daemon's `tasks` reply with a usable id. The row is built key
    by key, so a text field the daemon adds later can't get through.
    """
    agent_id = task["id"]
    # A name may be a room member's words unless the daemon says exactly that it isn't.
    is_own_name = task.get("name_is_room_text") is False
    row = {
        "id": agent_id,
        "name": task.get("name") if is_own_name else f"Manager {agent_id}",
        "updated_at": task.get("updatedAt", ""),
    }
    if not is_held_back(task):
        texts = {key: task.get(key, "") for key in ("next", "you")}
        return {**row, "pct": task.get("pct"), "status": task.get("status"), **texts}
    status = task.get("status")
    if not isinstance(status, str) or status not in STATUS_NUMBERS:
        status = "queued"
    pct = task.get("pct")
    # bool is an int subclass, and no agent's True is a percentage.
    if not isinstance(pct, int) or isinstance(pct, bool):
        pct = 0
    you = _HELD_BACK_YOU if status == "needs_you" else ""
    return {**row, "pct": pct, "status": status, "next": "", "you": you}
