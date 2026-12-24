"""Named managers' events: tool calls and turn ends reach a desktop shell, never the phone."""

import pytest

from signal_console.agents.bridge.translate import console_events
from signal_console.server.remote.handlers import remote_event
from signal_console.server.routes.desktop.events import desktop_event

LINE = {"agent": "s-1", "turn_id": "t-1", "named": True}
DELTA = LINE | {"type": "delta", "message_id": "m", "part": 0, "text": "hi"}


def _tool(name, tool_input):
    line = LINE | {"type": "tool_use", "name": name, "input": tool_input}
    return console_events(line)[0]


@pytest.mark.parametrize(
    ("tool", "tool_input", "detail"),
    [
        ("Bash", {"command": "ls\n-a", "description": "x"}, "ls\n-a"),
        ("Read", {"file_path": "a.txt"}, "a.txt"),
        ("mcp__x__y", {"a": 1, "b": "é"}, '{"a":1,"b":"é"}'),
        ("Bash", {"command": 7}, '{"command":7}'),
    ],
)
def test_a_tool_call_shows_what_it_touches(tool, tool_input, detail):
    name, data = _tool(tool, tool_input)
    assert (name, data["tool"], data["detail"], data["isCut"]) == ("tool", tool, detail, False)
    assert (data["agent"], data["turnId"]) == ("s-1", "t-1")


def test_a_long_detail_is_cut():
    data = _tool("Bash", {"command": "x" * 2001})[1]
    assert (len(data["detail"]), data["isCut"]) == (2000, True)


def test_only_named_lines_and_ended_turns_become_events():
    state = LINE | {"type": "state", "state": "idle"}
    assert console_events(state)[0][0] == "turn_end"
    assert console_events(state | {"state": "working"}) == []
    assert console_events(state | {"turn_id": None}) == []
    unnamed = {key: value for key, value in state.items() if key != "named"}
    assert console_events(unnamed) == []
    assert console_events(unnamed | {"type": "tool_use", "name": "Bash", "input": {}}) == []


def test_the_shell_gets_them_and_the_phone_does_not():
    named = console_events(DELTA)[0]
    other = console_events({key: value for key, value in DELTA.items() if key != "named"})[0]
    shown = desktop_event(*named)
    assert shown is not None and shown["text"] == "hi" and "isNamed" not in shown
    assert desktop_event(*other) is None
    assert "isNamed" not in remote_event(*named)
    for event in (_tool("Bash", {"command": "ls"}), ("turn_end", {"agent": "s-1"})):
        assert desktop_event(*event) == event[1]
        assert remote_event(*event) is None


def test_the_shell_tree_shows_a_named_managers_model_and_switch():
    switch = {
        "to_label": "/m/big.gguf, local",
        "state": "starting",
        "text": "To /m/big.gguf, local",
    }
    node = {"id": "s-1", "named": "0a1b2c3d", "name": "Desk", "model_label": "Opus"}
    node |= {"source": "claude", "model_switch": switch}
    tree = {"main": {"id": "main", "named": None}, "managers": [node]}
    shown = desktop_event("tree", {"tree": tree})["agents"]
    assert shown[0]["manager"] is None
    assert shown[1]["manager"] == {
        "name": "Desk",
        "model": {"label": "Opus", "isLocal": False},
        "switching": {
            "toLabel": "big.gguf, local",
            "state": "starting",
            "text": "To big.gguf, local",
        },
    }
