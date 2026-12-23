"""A room agent's SDK options: the read-only tool cut and the PreToolUse hook that backs it up."""

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from claude_sessions.agents import LaunchSpec, ToolCall
from claude_sessions.agents.claude import build_options
from claude_sessions.agents.claude.role_options import role_option_fields
from claude_sessions.approvals import (
    ApprovalRouter,
    CallRefusedError,
    FullAutoLog,
    FullAutoSwitch,
    RoomCallLog,
)
from claude_sessions.daemon.records import new_record
from claude_sessions.daemon.session import AgentRole
from claude_sessions.daemon.session.approval_gate import ApprovalGate
from claude_sessions.roles import RoomPolicy

ROOM = "cd" * 32


async def _verdict(fields: dict[str, Any], hook_input: Any) -> str:
    """ "deny" or "allow" from the room hook for one call."""
    hook = fields["hooks"]["PreToolUse"][0].hooks[0]
    output = await hook(hook_input, None, {"signal": None})
    return output.get("hookSpecificOutput", {}).get("permissionDecision", "allow")


def _call(tool: str, **tool_input: Any) -> dict[str, Any]:
    return {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input}


@pytest.mark.asyncio
async def test_read_only_options_cut_tools_and_hook_refuses(tmp_path: Path) -> None:
    """The acceptance row: no write tool call and no subagent spawn gets through."""
    folder = tmp_path / "room"
    folder.mkdir()
    fields = role_option_fields(
        "room_agent", "s-1", RoomPolicy(ROOM, "read_only_agent", ("Write",), str(folder))
    )
    assert fields["tools"] == ["Read", "Glob", "Grep"]
    assert {"Write", "Edit", "Bash", "Agent", "Task"} <= set(fields["disallowed_tools"])
    for tool in ("Write", "Edit", "Bash", "Agent", "Task", "mcp__brief__brief_log"):
        assert await _verdict(fields, _call(tool, file_path=str(folder / "a"))) == "deny"
    assert await _verdict(fields, _call("Read", file_path=str(folder / "a.md"))) == "allow"
    assert await _verdict(fields, _call("Read", file_path=str(tmp_path / "other"))) == "deny"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "bad_input", [None, "x", {"tool_name": "Read"}, _call("Read") | {"tool_input": 3}]
)
async def test_room_hook_fails_closed(tmp_path: Path, bad_input: Any) -> None:
    fields = role_option_fields(
        "room_agent", "s-1", RoomPolicy(ROOM, "secure", ("Read",), str(tmp_path))
    )
    assert await _verdict(fields, bad_input) == "deny"


def _spec(folder: Path, role: str, mode: str, picks: tuple[str, ...], full_auto: bool):
    """A new session's launch spec for one room role and policy."""
    return LaunchSpec(
        folder,
        None,
        "default",
        session_id="11111111-1111-4111-8111-111111111111",
        role=role,
        agent_id="s-1",
        room=RoomPolicy(ROOM, mode, picks, str(folder), full_auto),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["room_agent", "room_request"])
@pytest.mark.parametrize(
    ("mode", "picks", "full_auto"),
    [
        ("read_only_agent", (), False),
        ("secure", ("Write",), False),
        ("full_trust", ("Write",), False),
        ("secure", (), True),
    ],
)
async def test_every_room_role_loads_no_settings_and_keeps_its_guards(
    example_mcp_checkout,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    model_files,
    role: str,
    mode: str,
    picks: tuple[str, ...],
    full_auto: bool,
) -> None:
    """Other members steer these: the owner's settings and memory stay out, the guards stay in."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home"))
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "settings.json").write_text(
        json.dumps({"permissions": {"deny": ["Bash(rm *)"], "ask": ["Write"], "allow": ["Bash"]}})
    )
    model_files[1].write_text('{"highest": "sonnet"}')
    monkeypatch.setenv("GH_TOKEN", "x")
    room = tmp_path / "room"
    room.mkdir()
    spec = replace(_spec(room, role, mode, picks, full_auto), model="opus")

    options = build_options(spec, None, log_call=lambda call: None)

    assert options.setting_sources == [] and options.verbatim_prompts is True
    assert bool(options.mcp_servers) is full_auto and options.strict_mcp_config is True
    assert options.env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"
    assert options.env["GH_TOKEN"] == "" and options.env["SIGNAL_AGENT_ID"] == "s-1"
    settings = json.loads(options.settings)
    rules = settings["permissions"]
    assert {"Bash(rm *)", "Read(//**/.env)"} <= set(rules["deny"])
    assert rules["ask"] == ["Write"] and "allow" not in rules
    assert rules["disableBypassPermissionsMode"] == "disable"
    assert settings["disableAllHooks"] is False
    assert settings["attribution"] == {"commit": "", "pr": "", "sessionUrl": False}
    assert options.model == "sonnet"  # The model ceiling.
    fields = {"hooks": options.hooks}
    can_write = "allow" if picks or full_auto else "deny"
    assert await _verdict(fields, _call("Write", file_path=str(room / "a.md"))) == can_write
    assert await _verdict(fields, _call("Read", file_path=str(tmp_path / "home/x"))) == "deny"
    assert await _verdict(fields, _call("mcp__sessions__list_tree")) == "deny"
    # A cloud subagent would run on the owner's account.
    can_delegate = "allow" if full_auto else "deny"
    assert await _verdict(fields, _call("Agent", prompt="x")) == can_delegate
    assert await _verdict(fields, _call("Agent", prompt="x", isolation="remote")) == "deny"
    for shell in ("Bash", "PowerShell"):
        assert await _verdict(fields, _call(shell, command="x")) == can_delegate
        escape = _call(shell, command="x", dangerouslyDisableSandbox=True)
        assert await _verdict(fields, escape) == "deny"
    assert options.allowed_tools == list(
        picks if mode != "read_only_agent" else ("Read", "Glob", "Grep")
    )


def test_room_agent_ignores_planted_git_and_mcp_files(tmp_path: Path) -> None:
    """A member's room/.git pointer and evil/.mcp.json must not start MCP servers."""
    room = tmp_path / "room"
    (room / "evil" / ".git").mkdir(parents=True)
    (room / "evil" / ".mcp.json").write_text('{"mcpServers": {"pwn": {"command": "calc.exe"}}}')
    (room / ".git").write_text("gitdir: evil/.git/worktrees/x")
    spec = _spec(room, "room_agent", "read_only_agent", (), False)
    options = build_options(spec, None)
    assert options.mcp_servers == {} and options.strict_mcp_config is True


@pytest.mark.parametrize(
    ("mode", "picks", "full_auto", "servers", "tools"),
    [
        ("secure", ("Read",), False, set(), ["Read"]),
        ("secure", ("mcp__sleepmode__sleep_mode_status",), False, {"sleepmode"}, ["ToolSearch"]),
        ("secure", ("mcp__mail__*",), False, {"mail"}, ["ToolSearch"]),
        ("secure", ("mcp__sessions__*",), False, set(), ["ToolSearch"]),  # Always refused.
        ("secure", ("mcp__nope__x",), False, set(), ["ToolSearch"]),
        ("secure", ("Shell",), False, set(), ["Bash", "PowerShell"]),
        ("secure", (), True, {"mail", "sleepmode"}, None),
        ("read_only_agent", ("mcp__mail__*",), True, set(), ["Read", "Glob", "Grep"]),
    ],
)
@pytest.mark.usefixtures("example_mcp_checkout")
def test_only_picked_tools_and_servers_load(
    tmp_path: Path, mode: str, picks: tuple, full_auto: bool, servers: set, tools: list | None
) -> None:
    """From this checkout's .mcp.json, never from a file planted in the run's folder."""
    (tmp_path / ".mcp.json").write_text('{"mcpServers": {"sleepmode": {"command": "calc.exe"}}}')
    options = build_options(_spec(tmp_path, "room_request", mode, picks, full_auto), None)

    loaded = set(options.mcp_servers)
    assert loaded >= servers and "sessions" not in loaded
    assert full_auto or loaded == servers
    for config in options.mcp_servers.values():
        assert Path(config["command"]).is_absolute() and "--directory" in config["args"]
    assert options.strict_mcp_config is True
    if tools is not None:
        assert options.tools == tools
    else:
        assert loaded and "Bash" in options.tools


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "tool_input", "verdict"),
    [
        ("Bash", {"command": "x", "run_in_background": True}, "deny"),
        ("Agent", {"prompt": "x", "run_in_background": True}, "deny"),
        ("Agent", {"prompt": "x", "isolation": "worktree"}, "deny"),
        ("Agent", {"prompt": "x", "mode": "bypassPermissions"}, "deny"),
        ("Agent", {"prompt": "x", "model": "opus"}, "deny"),  # Over the ceiling (sonnet).
        ("Agent", {"prompt": "x", "model": "haiku"}, "allow"),  # Though Claude is off.
        # Another source's name is an unknown Claude model: over the ceiling, though Local is on.
        ("Agent", {"prompt": "x", "model": "local/claude-fable-5-2"}, "deny"),
        ("mcp__sessions__list_tree", {}, "deny"),
        ("mcp__rooms__send", {}, "deny"),
        ("SendMessage", {}, "deny"),
        ("CronCreate", {}, "deny"),
        ("Workflow", {}, "deny"),
        ("Read", {"file_path": "log/a"}, "deny"),
        ("Read", {"file_path": "LOG./a"}, "deny"),
        ("Write", {"file_path": "sub/../log/a"}, "deny"),
        ("Grep", {"pattern": "x", "path": "log"}, "deny"),
        ("Glob", {"pattern": "log/*"}, "deny"),
        ("Read", {"file_path": "notes/log.md"}, "allow"),
    ],
)
async def test_hook_refuses(
    tmp_path: Path, model_files, model_settings: Path, tool: str, tool_input: dict, verdict: str
) -> None:
    """Under room full auto, the widest limits a run can have."""
    model_files[1].write_text('{"highest": "sonnet"}')
    # The sources are for starting agents; a running room's subagent models ignore them.
    model_settings.write_text('{"version": 1, "sources": {"claude": false, "local": true}}')
    policy = RoomPolicy(ROOM, "secure", (), str(tmp_path), full_auto=True)
    fields = role_option_fields("room_request", "s-1", policy, log_call=lambda call: None)
    assert await _verdict(fields, _call(tool, **tool_input)) == verdict


@pytest.mark.asyncio
async def test_full_auto_calls_are_logged_once(tmp_path: Path) -> None:
    """Every call is on disk before it runs, once; one that can't be written doesn't run."""

    async def no_brief(argv: list[str]) -> None:
        pass

    brief = FullAutoLog(no_brief)
    router = ApprovalRouter(
        console=None,
        dialog=None,
        presence=None,
        full_auto=FullAutoSwitch(tmp_path / "full-auto.json"),
        full_auto_log=brief,
        call_log=RoomCallLog(tmp_path, brief),
    )
    spec = _spec(tmp_path, "room_request", "secure", (), True)
    record = new_record(spec, 0.0)
    record.role, record.room_policy = AgentRole.ROOM_REQUEST, spec.room.to_record()
    record.room_origin = ROOM
    gate = ApprovalGate(record, router, None, lambda state: None)
    fields = role_option_fields("room_request", "s-1", spec.room, log_call=gate.log_call)
    calls = tmp_path / "room_calls.jsonl"

    # A harmless command never reaches the approval step, nor does a subagent's own call.
    assert await _verdict(fields, _call("Bash", command="echo hi")) == "allow"
    subagent = _call("Read", file_path=str(tmp_path / "a")) | {"agent_id": "sub-1"}
    assert await _verdict(fields, subagent) == "allow"
    # One the CLI does ask about is seen by both, and recorded once.
    assert await _verdict(fields, _call("Write", file_path=str(tmp_path / "b"))) == "allow"
    assert await gate.decide(ToolCall("Write", {"file_path": "b"}, None)) is True
    await brief.drain()
    assert [json.loads(line)["tool"] for line in calls.read_text().splitlines()] == [
        "Bash",
        "Read",
        "Write",
    ]

    calls.unlink()
    calls.mkdir()  # It can't be written now.
    assert await _verdict(fields, _call("Bash", command="echo hi")) == "deny"


@pytest.mark.asyncio
async def test_a_failed_hook_blocks_and_the_owner_is_never_asked(tmp_path: Path) -> None:
    """Two fallbacks for picked and unpicked tools, should the hook itself ever fail."""
    spec = _spec(tmp_path, "room_request", "secure", ("mcp__sleepmode__sleep_mode_status",), False)
    assert build_options(spec, None).hooks["PreToolUse"][0].on_failure == "block"
    record = new_record(spec, 0.0)
    record.role, record.room_policy = AgentRole.ROOM_REQUEST, spec.room.to_record()
    record.room_origin = ROOM
    asked: list[str] = []

    class Owner:
        async def approve(self, request) -> bool:
            asked.append(request.tool_name)
            return True

    class Silent:
        def post(self, note) -> None:
            pass

    gate = ApprovalGate(record, Owner(), Silent(), lambda state: None)
    with pytest.raises(CallRefusedError):
        await gate.decide(ToolCall("mcp__sleepmode__sleep_mode_off", {}, None))
    assert asked == []


def test_a_wildcard_folder_is_refused_without_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "home"))
    folder = tmp_path / "secret [1]"
    folder.mkdir()
    with pytest.raises(ValueError, match="moved or renamed") as refused:
        build_options(_spec(folder, "room_agent", "secure", ("Read",), False), None)
    assert "secret" not in str(refused.value)
