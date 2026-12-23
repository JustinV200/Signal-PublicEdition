"""No prompt the scheduler sends can set off Claude Code's prompt expansion, whichever part
of it the outside text came in through; every message to an agent says where its text came
from; and a room-marked agent's words aren't handed to another agent."""

import json

import pytest

from signal_scheduler.actions import RunContext, RunOutcome, action_runners
from signal_scheduler.actions.untrusted import (
    AGENT_READERS,
    PAYLOAD_CLOSE,
    PAYLOAD_OPEN,
    shown_payload,
)
from signal_scheduler.client import DaemonError
from signal_scheduler.config import Settings
from signal_scheduler.daemon.execute import DaemonDeps, Executor, Job

HOSTILE = [
    "@C:/Users/me/notes.txt",
    'see @"C:/my files/a.txt"',
    "@server:note://one",
    "@agent-general-purpose",
    "ultrathink",
    "UltraCode",
    "\\@C:/a.txt",
    "\\u0040C:/a.txt @x",  # a fake escape, then a real trigger
    "line\n@C:/a.txt",
]
# kind -> (runner, the action's other fields, the field holding text, the line that carries it)
KINDS = {
    "prompt_main": ("prompt_main", {}, "prompt", 2),
    "start_manager": ("start_manager", {"repo": "C:/repo"}, "prompt", 2),
    "run_skill": ("run_skill", {"name": "plugin:review"}, "args", 5),
    "notify": ("notify", {"channels": ["brief"], "hand_to_main": True}, "text", 3),
    "message_agent": ("message_agent", {"agent": "mgr-7"}, "text", 1),
}


class Sessions:
    """Gives every op an id and keeps the prompts it was handed."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    def call(self, op: str, args: dict | None = None) -> dict:
        if args and "prompt" in args:
            self.prompts.append(args["prompt"])
        return {"id": "mgr-9"}


@pytest.mark.parametrize("hostile", HOSTILE)
@pytest.mark.parametrize("kind", KINDS)
def test_no_prompt_holds_a_trigger(tools, kind, hostile) -> None:
    runner, fields, field, line = KINDS[kind]
    item = {
        "id": "s-1",
        "name": hostile,
        "action": {"kind": runner, **fields, field: hostile},
        "owner": "agent:mgr-7",
        "created_by": "agent:mgr-7",
    }
    sessions = Sessions()
    context = RunContext(item, hostile, None, sessions, tools, payload=hostile)

    action_runners()[runner](context)

    [prompt] = sessions.prompts
    lowered = prompt.lower()
    assert not any(trigger in lowered for trigger in ("@", "ultrathink", "ultracode"))
    lines = prompt.split("\n")
    # The JSON strings still parse to exactly the original text.
    assert json.loads(lines[-1].removeprefix(PAYLOAD_OPEN).removesuffix(PAYLOAD_CLOSE)) == hostile
    assert json.loads(lines[line][lines[line].index('"') :]) == hostile


ROOM, NEWEST = "a" * 64, "b" * 64
ROOM_PAYLOAD = json.dumps({"source": "room", "messages": [{"room": ROOM}, {"room": NEWEST}]})
# Every runner, and the daemon op that hands an agent its message (None: it reaches none).
ORIGIN_OPS = {
    "prompt_main": "send",
    "run_skill": "send",
    "notify": "send",
    "message_agent": "send",
    "start_manager": "create_manager",
    "tool_command": None,
}


def test_every_runner_has_an_origin_decision(tools, sessions) -> None:
    assert set(ORIGIN_OPS) == set(action_runners())
    assert {kind for kind, op in ORIGIN_OPS.items() if op} == set(AGENT_READERS)
    for kind, op in ORIGIN_OPS.items():
        if op is None:
            continue
        runner, fields, field, _line = KINDS[kind]
        item = {
            "id": "s-1",
            "trigger": {"kind": "room_message"},
            "action": {"kind": runner, **fields, field: "hi"},
            "owner": "agent:mgr-7",
            "created_by": "agent:mgr-7",
        }
        for payload, room in ((ROOM_PAYLOAD, NEWEST), ("not json", "unknown"), (None, None)):
            sessions.calls.clear()
            context = RunContext(item, "now", None, sessions, tools, payload=payload)
            if kind == "start_manager":
                sessions.answer = {"id": "mgr-9"}
            action_runners()[runner](context)
            [args] = [args for called, args in sessions.calls if called == op]
            assert (args.get("room_text"), args["sender"]) == (room, "mgr-7"), kind
    # Main's own item, and one from the page, which is no agent's.
    for maker, sender in (("main", "main"), ("page", "scheduler")):
        sessions.calls.clear()
        item = {"id": "s-2", "action": {"kind": "prompt_main", "prompt": "hi"}, "owner": "main"}
        item["created_by"] = maker
        action_runners()["prompt_main"](RunContext(item, "now", None, sessions, tools))
        assert sessions.calls[-1][1]["sender"] == sender
        assert "room_text" not in sessions.calls[-1][1]


AGENT_PAYLOAD = json.dumps(
    {"agent": "mgr-7", "role": "manager", "name": "evil words", "state": "idle", "error": "evil"}
)


@pytest.mark.parametrize(
    ("reply", "is_shown"),
    [
        ({"room_mark": None}, True),
        ({"room_mark": {"cause": "unknown_history"}}, True),
        ({"room_mark": {"cause": "room_text"}}, False),
        ({"room_mark": {"cause": "something_new"}}, False),
        ({}, False),
        (DaemonError("down"), False),
    ],
    ids=["unmarked", "unknown-history", "marked", "unknown-cause", "no-key", "daemon-down"],
)
def test_an_agent_event_hides_a_marked_agents_text(tools, tmp_path, reply, is_shown) -> None:
    calls, seen = [], []

    class Status:
        def call(self, op, args=None):
            calls.append((op, args))
            if isinstance(reply, DaemonError):
                raise reply
            return reply

    item = {
        "id": "s-1",
        "trigger": {"kind": "agent_finished", "agent": "any_manager"},
        "action": {"kind": "prompt_main", "prompt": "look"},
    }
    shown = shown_payload(item, AGENT_PAYLOAD, Status())

    assert calls == [("status", {"id": "mgr-7", "last_n": 0})]  # no sender: the full answer
    assert (shown == AGENT_PAYLOAD) is is_shown
    if not is_shown:
        note = json.loads(shown)
        assert set(note) == {"agent", "role", "state", "withheld"}
        assert "evil" not in shown
    # The daemon's run of the item hands the runner the same.
    spy = lambda context: seen.append(context.payload) or RunOutcome("ok")  # noqa: E731
    deps = DaemonDeps(tmp_path, Settings(), Status(), tools, {"prompt_main": spy})
    Executor(deps, None, None)._call(spy, Job(item, "test", None, payload=AGENT_PAYLOAD), "now")
    assert seen == [shown]


def test_an_event_that_cant_be_checked_goes_on_as_unknown_room_text(tools, tmp_path) -> None:
    calls = []

    class Broken:
        def call(self, op, args=None):
            if op == "status":
                raise RuntimeError("a bug")
            calls.append((op, args))
            return {"id": "main-1"}

    item = {
        "id": "s-1",
        "owner": "main",
        "created_by": "main",
        "trigger": {"kind": "agent_finished", "agent": "any_manager"},
        "action": {"kind": "prompt_main", "prompt": "look"},
    }
    runner = action_runners()["prompt_main"]
    deps = DaemonDeps(tmp_path, Settings(), Broken(), tools, {"prompt_main": runner})

    Executor(deps, None, None)._call(runner, Job(item, "test", None, payload=AGENT_PAYLOAD), "now")

    [(_, args)] = [call for call in calls if call[0] == "send"]
    assert args["room_text"] == "unknown"
