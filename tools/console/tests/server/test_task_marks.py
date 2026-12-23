"""board_row keeps a marked agent's text, and a possible room member's name, off the board."""

import json

import pytest

from signal_console.server.task_marks import board_row

_PLANTED = "ROOMTEXT"
_NO_KEY = object()


def _task(mark=_NO_KEY, **changes):
    task = {"id": "s-1a2b3c4d", "name": "Fix it", "name_is_room_text": False, "pct": 30,
            "status": "building", "next": _PLANTED, "you": _PLANTED,
            "current_task": _PLANTED, "made_up": _PLANTED,
            "updatedAt": "2026-12-21T10:00:00+00:00"}  # fmt: skip
    if mark is not _NO_KEY:
        task["room_mark"] = mark
    return {**task, **changes}


@pytest.mark.parametrize("mark", [None, {"cause": "unknown_history"}])
def test_an_unmarked_or_unknown_history_task_keeps_its_text(mark):
    row = board_row(_task(mark))
    assert (row["next"], row["you"], row["name"]) == (_PLANTED, _PLANTED, "Fix it")
    assert set(row) == {"id", "name", "pct", "status", "next", "you", "updated_at"}


@pytest.mark.parametrize(
    "mark",
    [
        _NO_KEY,
        False,
        0,
        {},
        [],
        "",
        "unknown_history",
        "Unknown_History",
        {"cause": ["unknown_history"]},
        {"cause": "Unknown_History"},
        {"cause": "room_text"},
        {"cause": "agent"},
        {"cause": "something_new"},
    ],
)
def test_any_other_mark_leaves_no_agent_text_in_the_row(mark):
    row = board_row(_task(mark))
    assert _PLANTED not in json.dumps(row)
    assert set(row) == {"id", "name", "pct", "status", "next", "you", "updated_at"}


@pytest.mark.parametrize(
    ("status", "pct", "shown"),
    [
        ("review", 80, ("review", 80, "")),
        ("building", 20, ("building", 20, "")),
        ("needs_you", 60, ("needs_you", 60, "Open it on the console.")),
        ("queued", 0, ("queued", 0, "")),
        ("done", 100, ("done", 100, "")),
        (_PLANTED, _PLANTED, ("queued", 0, "")),
        (["done"], True, ("queued", 0, "")),
    ],
)
def test_a_held_back_row_keeps_only_a_known_status_and_a_number(status, pct, shown):
    row = board_row(_task({"cause": "agent"}, status=status, pct=pct))
    assert (row["status"], row["pct"], row["you"]) == shown
    assert row["next"] == ""


@pytest.mark.parametrize("mark", [None, {"cause": "room_text"}])
@pytest.mark.parametrize(
    ("flag", "name"),
    [(False, "Fix it")]
    + [(flag, "Manager s-1a2b3c4d") for flag in (True, _NO_KEY, None, 0, "false")],
)
def test_a_name_shows_only_when_it_is_surely_not_room_text(mark, flag, name):
    task = _task(mark, name_is_room_text=flag)
    if flag is _NO_KEY:
        del task["name_is_room_text"]
    assert board_row(task)["name"] == name
