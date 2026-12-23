"""calls and the answerer: exact names only, and one card per call."""

from pathlib import Path

import pytest

from claude_sessions.agents.acp.opencode.calls import to_call
from claude_sessions.agents.acp.opencode.profile import OpenCodeAnswerer
from claude_sessions.agents.adapter import LaunchSpec, ToolCall
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.approvals import describe_tool_call, is_shown_whole
from claude_sessions.roles import limits_for

SERVERS = ("sessions", "browser", "browser-docker")


def _asked(name, call_id: str = "c1", **raw) -> dict:
    return {"toolCallId": call_id, "name": name, "kind": "execute", "rawInput": raw}


@pytest.mark.parametrize(
    ("name", "raw", "tool"),
    [
        ("shell", {"command": "ls", "cwd": "."}, "Bash"),
        ("read", {"path": "a"}, "Read"),
        ("edit", {"filePath": "a"}, "Edit"),
        ("write", {"path": "a", "content": "x"}, "Write"),
        ("glob", {"pattern": "*"}, "Glob"),
        ("sessions_report_progress", {"a": 1}, "mcp__sessions__report_progress"),
        ("browser-docker_click", {"a": 1}, "mcp__browser-docker__click"),
    ],
)
def test_listed_names(tmp_path: Path, name: str, raw: dict, tool: str) -> None:
    converted = to_call(_asked(name, **raw), SERVERS, tmp_path)
    assert converted is not None and converted[0].tool_name == tool


@pytest.mark.parametrize(
    ("name", "raw"),
    [
        (None, {"command": "ls"}),  # `kind` alone never names a tool.
        ("shell", {}),
        ("Shell", {"command": "ls"}),
        ("bash", {"command": "ls"}),
        ("grep", {"pattern": "x"}),
        ("opencode_worktree_remove", {"a": 1}),
        ("webfetch", {"url": "x"}),
        ("execute", {"code": "x"}),
        ("mail_mail_read", {"a": 1}),  # A server Signal didn't pass.
        ("sessions_", {"a": 1}),
        ("read", {"path": "a", "filePath": "/etc/passwd"}),
        ("read", {"limit": 3}),
    ],
)
def test_only_listed_names(tmp_path: Path, name, raw: dict) -> None:
    assert to_call(_asked(name, **raw), SERVERS, tmp_path) is None


@pytest.mark.parametrize(
    "raw",
    [
        {"command": "ls", "background": True},
        {"command": "ls", "workdir": "/etc"},
        {"command": "ls", "workdir": "../.."},
        {"command": "ls", "cwd": "/"},
    ],
)
def test_background_and_outside_workdir_refused(tmp_path: Path, raw: dict) -> None:
    assert to_call(_asked("shell", **raw), SERVERS, tmp_path) is None


def test_inside_workdir_is_shown(tmp_path: Path) -> None:
    call, _ = to_call(_asked("shell", command="ls", workdir="sub"), SERVERS, tmp_path)
    assert call.title == "Run a command in sub" and "sub" in call.tool_input["description"]


@pytest.mark.asyncio
async def test_same_call_asked_twice_shows_one_card(tmp_path: Path) -> None:
    cards: list[ToolCall] = []

    async def decide(call: ToolCall) -> bool:
        cards.append(call)
        return True

    spec = LaunchSpec(tmp_path, "m", "default", "s", role="manager")
    gate = ToolGate(spec, limits_for("manager"), decide, None)
    answerer = OpenCodeAnswerer(gate, (), tmp_path)
    outside = _asked("read", path="/etc/hostname")
    answerer.see({"sessionUpdate": "tool_call", "toolCallId": "c1"})
    assert await answerer.allows(outside) and await answerer.allows(outside)
    assert len(cards) == 1
    assert not await answerer.allows(_asked("read", path="/etc/shadow"))  # Same id, other input.
    answerer.see({"sessionUpdate": "tool_call", "toolCallId": "c1"})  # A new call under the id.
    assert await answerer.allows(outside)
    assert len(cards) == 2


def test_an_mcp_tool_needs_no_arguments(tmp_path: Path) -> None:
    listed = to_call(_asked("sessions_list_tree"), ("sessions",), tmp_path)
    assert listed is not None and listed[0].tool_name == "mcp__sessions__list_tree"
    for name in ("shell", "read", "edit", "write", "glob"):
        assert to_call(_asked(name), ("sessions",), tmp_path) is None, name
    for raw in (None, "x", []):
        assert (
            to_call({**_asked("sessions_list_tree"), "rawInput": raw}, ("sessions",), tmp_path)
            is None
        )


@pytest.mark.parametrize("key", ["cwd", "workdir"])
def test_a_folder_inside_is_named_on_the_card(tmp_path: Path, key: str) -> None:
    raw = {"command": "ls", key: "sub"}
    call, _ = to_call(_asked("shell", **raw), SERVERS, tmp_path)
    shown = describe_tool_call(call.tool_name, call.tool_input, call.title)
    assert "sub" in shown or not is_shown_whole(call.tool_name, call.tool_input, call.title)
