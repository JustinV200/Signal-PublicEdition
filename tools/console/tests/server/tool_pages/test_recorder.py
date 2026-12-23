"""The recorder turns feed events into the activity rows the tool pages show."""

import pytest

from signal_console.server.tool_pages import ActivityLog, ActivityRecorder

OWNERS = {"analysis-chamber": ["analysis-chamber"], "sessions": ["sessions"]}
PAGE_SENT = ("message", {"id": "m1", "role": "you", "text": "how is run 3?", "via": "page:usage"})
DELIVERY = ("delivery", {"id": "d1", "messageId": "m1", "status": "sent", "turnId": "t1"})
REPLY = ("message", {"id": "r1", "role": "claude", "turnId": "t1", "text": "fine"})
APPROVAL = {"id": "a-1", "agent": "m-1", "description": "start a run"}
CHAMBER_ASK = ("approval", {**APPROVAL, "tool": "mcp__analysis-chamber__chamber_start"})
BASH_ASK = ("approval", {**APPROVAL, "tool": "Bash"})
RESOLVED = ("approval_resolved", {"approvalId": "a-1", "allow": True, "outcome": "answered"})


def _tree(*managers):
    return ("tree", {"tree": {"main": {"id": "main"}, "managers": list(managers)}})


def _manager(pct, name="Budget", **extra):
    return {"id": "m-1", "name": name, "model": "sonnet", "progress_pct": pct, **extra}


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        (
            [PAGE_SENT, DELIVERY, REPLY, REPLY],  # a second reply part writes no second row
            [
                ("usage", "sent", '"how is run 3?"'),
                ("usage", "reply", "Main answered (open in Home)"),
            ],
        ),
        (
            [_tree(_manager(10)), CHAMBER_ASK, RESOLVED],
            [
                ("analysis-chamber", "asked", 'Budget asked to use chamber_start: "start a run"'),
                ("sessions", "asked", 'Budget asked to use chamber_start: "start a run"'),
                ("analysis-chamber", "allowed", "you allowed it"),
                ("sessions", "allowed", "you allowed it"),
            ],
        ),
        (
            [
                BASH_ASK,
                ("approval_resolved", {**RESOLVED[1], "allow": False, "outcome": "timed_out"}),
            ],
            [
                ("sessions", "asked", 'an agent asked to use Bash: "start a run"'),
                ("sessions", "denied", "denied: timed_out"),
            ],
        ),
        (
            [
                _tree(),  # the baseline: nothing is news
                _tree(_manager(None)),
                _tree(_manager(40, next_step="write tests")),
                _tree(),
            ],
            [
                ("sessions", "started", "manager started: Budget (sonnet)"),
                ("sessions", "progress", "Budget reported 40%: write tests"),
                ("sessions", "removed", "manager removed: Budget"),
            ],
        ),
    ],
)
def test_recorder_rows(tmp_path, events, expected):
    log = ActivityLog(tmp_path)
    recorder = ActivityRecorder(log, OWNERS)

    for name, data in events:
        recorder.observe(name, data)

    rows = [
        (tool, row["kind"], row["text"])
        for tool in ("usage", "analysis-chamber", "sessions")
        for row in reversed(log.read(tool)[0])
    ]
    assert sorted(rows) == sorted(expected)
