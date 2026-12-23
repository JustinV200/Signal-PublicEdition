"""HardwareActivity turns feed events into the hardware tools' activity rows."""

import pytest

from signal_console.server.tool_pages import ActivityLog
from signal_console.server.tool_pages.hardware import HardwareActivity


def _action(tool, text="Stop whiteboard", message_id="m1"):
    return ("message", {"id": message_id, "kind": "action", "text": text, "tool": tool})


def _delivery(status, message_id="m1", **extra):
    return ("delivery", {"messageId": message_id, "status": status, **extra})


def _voice(kind, text):
    return ("voice", {"kind": kind, "text": text})


def _board(view, saves=(), online=True, error=None):
    board = {"view": view, "online": online, "saves": [{"name": n} for n in saves]}
    board["error"] = error
    return ("state", {"board": board})


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        (
            [_action("whiteboard"), _delivery("running"), _delivery("done", result="Stopped.")],
            [("whiteboard", "action", "Stop whiteboard · done: Stopped.")],
        ),
        (
            [_action("audiohub", "Start voice"), _delivery("failed", error="no mic")],
            [("audiohub", "action", "Start voice · failed: no mic")],
        ),
        (
            [
                _voice("heard", "hello"),
                _voice("said", "hi"),
                _voice("heard", "a"),
                _voice("heard", "b"),
            ],
            [("audiohub", "heard", '"hello" · answered')],
        ),
        (
            [_voice("note", "error: the mic went away"), _voice("note", "listening")],
            [("audiohub", "error", "the mic went away")],
        ),
        (
            # The first state is a baseline; going off logs no `deleted` rows.
            [
                _board("todo", ["a"]),
                _board("items", ["a", "b"]),
                _board(None, [], online=False),
            ],
            [
                ("whiteboard", "view", "a drawing (was the to-do list)"),
                ("whiteboard", "saved", '"b"'),
            ],
        ),
        (
            # A save name's hidden characters are escaped (quote_name), never passed through.
            [_board("todo", []), _board("todo", ["x\u202ey"])],
            [("whiteboard", "saved", '"x\\u202ey"')],
        ),
        (
            # A daemon answering badly reports no saves: no `deleted`, and none `saved` after.
            [_board("todo", ["a"]), _board("todo", [], error="bad answer"), _board("todo", ["a"])],
            [],
        ),
    ],
)
def test_hardware_rows(tmp_path, events, expected):
    log = ActivityLog(tmp_path)
    activity = HardwareActivity(log)

    for name, data in events:
        activity.observe(name, data)

    rows = [
        (tool, row["kind"], row["text"])
        for tool in ("audiohub", "whiteboard", "sleepmode")
        for row in reversed(log.read(tool)[0])
    ]
    assert sorted(rows) == sorted(expected)
