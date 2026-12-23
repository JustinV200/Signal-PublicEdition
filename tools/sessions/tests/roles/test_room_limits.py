"""Room agent tool limits: the per-mode tool table, refused modes and picks, no-policy fallback."""

import json

import pytest

from claude_sessions.agents.claude.role_options import role_option_fields
from claude_sessions.agents.mcp_servers import room_mcp_servers
from claude_sessions.roles import (
    ROOM_FALLBACK_LIMITS,
    RoomPolicy,
    check_picks,
    limits_for,
    room_limits,
)

ROOM = "ab" * 32
FOLDER = "/rooms/demo"
READ_ONLY, SECURE, FULL_TRUST = "read_only_agent", "secure", "full_trust"


def _allowed(mode: str, picks: list[str], tool: str, full_auto: bool = False) -> bool:
    policy = RoomPolicy(ROOM, mode, tuple(picks), FOLDER, full_auto)
    return room_limits(policy).is_allowed(tool)


@pytest.mark.parametrize(
    ("mode", "picks", "tool", "expected"),
    [
        (READ_ONLY, [], "Read", True),
        (READ_ONLY, [], "Glob", True),
        (READ_ONLY, [], "Grep", True),
        # Picks never widen a read-only agent: writes, shell, subagents and every MCP tool stay out.
        *[
            (READ_ONLY, ["Bash", "Write", "Agent", "mcp__brief__*"], tool, False)
            for tool in (
                "Bash",
                "Edit",
                "Write",
                "Agent",
                "Task",
                "NotebookEdit",
                "WebFetch",
                "mcp__browser__navigate",
                "mcp__brief__brief_log",
            )
        ],
        (SECURE, ["Bash", "mcp__mail__*"], "Bash", True),
        (SECURE, ["Bash", "mcp__mail__*"], "mcp__mail__mail_send", True),
        (SECURE, ["Bash", "mcp__mail__*"], "ToolSearch", True),
        (SECURE, ["Bash", "mcp__mail__*"], "Write", False),
        (FULL_TRUST, ["Agent"], "Agent", True),
        (FULL_TRUST, ["Agent"], "Bash", False),
        # No pick lifts the always-refused set.
        *[
            (mode, [tool], tool, False)
            for mode in (SECURE, FULL_TRUST)
            for tool in (
                "mcp__sessions__create_manager",
                "mcp__scheduler__schedule_add",
                "mcp__desktop__click",
                "mcp__sessions__answer_approval",
                "SandboxNetworkAccess",
            )
        ],
    ],
)
def test_room_tool_table(mode: str, picks: list[str], tool: str, expected: bool) -> None:
    assert _allowed(mode, picks, tool) is expected


@pytest.mark.parametrize(
    ("mode", "tool", "expected"),
    [
        # Room full auto: a fixed list of built-ins, and MCP tools but the always-refused set.
        (SECURE, "Bash", True),
        (SECURE, "mcp__mail__mail_send", True),
        (SECURE, "mcp__sessions__create_manager", False),
        (SECURE, "mcp__desktop__click", False),
        (SECURE, "mcp__scheduler__schedule_add", False),
        (SECURE, "mcp__sessions__answer_approval", False),
        (SECURE, "AskUserQuestion", False),
        (SECURE, "SavePlugin", False),
        (SECURE, "ToolOfALaterCli", False),
        # Read-only ignores it.
        (READ_ONLY, "Read", True),
        (READ_ONLY, "Bash", False),
    ],
)
def test_room_full_auto_table(mode: str, tool: str, expected: bool) -> None:
    assert _allowed(mode, ["Read"], tool, full_auto=True) is expected


def test_stored_policy_keeps_full_auto_strictly() -> None:
    policy = RoomPolicy(ROOM, SECURE, (), FOLDER, True)
    assert RoomPolicy.from_record(ROOM, policy.to_record()) == policy
    assert not RoomPolicy.from_record(ROOM, {**policy.to_record(), "full_auto": "yes"}).full_auto


@pytest.mark.parametrize(
    "bad",
    [
        "Bash",
        5,
        ["Bash", 5],
        ["has space"],
        ["mcp__a__b__c__d"],
        ["x"] * 65,
        # "*" only as every tool of one named server.
        ["mcp__*"],
        ["Bash__*"],
        ["mcp__mail__send__*"],
    ],
)
def test_bad_picks_refused(bad: object) -> None:
    with pytest.raises(ValueError):
        check_picks(bad)


def test_a_whole_named_server_is_a_pick() -> None:
    assert check_picks(["mcp__mail__*"]) == ("mcp__mail__*",)


def test_chat_only_has_no_agent() -> None:
    with pytest.raises(ValueError, match="No room agent in this room"):
        room_limits(RoomPolicy(ROOM, "chat_only", (), FOLDER))


def test_room_role_without_policy_denies_everything() -> None:
    assert limits_for("room_agent") is limits_for("room_request") is ROOM_FALLBACK_LIMITS
    assert not any(ROOM_FALLBACK_LIMITS.is_allowed(t) for t in ("Read", "Bash", "mcp__brief__x"))
    fields = role_option_fields("room_agent", "s-1", None)
    assert fields["allowed_tools"] == [] and "mcp__sessions" in fields["disallowed_tools"]


ROOMS_TOOLS = (
    "room_list",
    "room_read",
    "intent_start",
    "intent_end",
    "share_file",
    "ask_member_agent",
    "wip_peers",
)


@pytest.mark.parametrize("role", ["room_agent", "room_request"])
@pytest.mark.parametrize(
    ("mode", "picks", "full_auto"),
    [
        (SECURE, (), False),
        (SECURE, ("mcp__rooms__*", "mcp__rooms__share_file"), False),
        (FULL_TRUST, ("Shell",), False),
        (FULL_TRUST, (), True),
        (READ_ONLY, ("mcp__rooms__*",), False),
    ],
)
def test_room_roles_never_reach_rooms(
    tmp_path, role: str, mode: str, picks: tuple[str, ...], full_auto: bool
) -> None:
    """Other members steer these runs: the rooms tools would share files and sign as the owner."""
    (tmp_path / ".mcp.json").write_text(
        json.dumps({"mcpServers": {"rooms": {"command": "uv", "args": ["run", "rooms", "mcp"]}}})
    )
    policy = RoomPolicy(ROOM, mode, picks, str(tmp_path), full_auto)
    fields = role_option_fields(role, "s-1", policy)
    limits = room_limits(policy)

    for tool in ROOMS_TOOLS:
        assert not limits.is_allowed(f"mcp__rooms__{tool}")
    assert "mcp__rooms" in fields["disallowed_tools"]
    assert "rooms" not in room_mcp_servers(policy, tmp_path)
    if not picks and not full_auto:
        assert not limits.is_allowed("Bash") and not limits.is_allowed("PowerShell")


@pytest.mark.parametrize(
    ("record", "mode", "can_ask"),
    [
        ({"may_ask": True}, SECURE, True),
        ({"may_ask": True}, READ_ONLY, True),
        ({"may_ask": False}, SECURE, False),
        ({}, SECURE, False),  # a record written before the field
        ({"may_ask": "yes"}, SECURE, False),
    ],
)
def test_the_ask_tool_is_for_runs_that_may_ask(record: dict, mode: str, can_ask: bool) -> None:
    saved = {"mode": mode, "picks": [], "folder": FOLDER} | record
    limits = room_limits(RoomPolicy.from_record(ROOM, saved))

    assert limits.is_allowed("AskUserQuestion") is can_ask
    assert ("AskUserQuestion" in limits.builtin_tools) is can_ask
    assert "AskUserQuestion" not in limits.auto_approved
