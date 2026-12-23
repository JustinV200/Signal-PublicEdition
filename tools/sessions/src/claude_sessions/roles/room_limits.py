"""Room agent tool limits: what a room's agent may call, fixed by the room's mode (spec 7.7a, 7.8).

The mode strings are the rooms tool's (full_trust, secure, read_only_agent, chat_only). A
RoomPolicy is the part of a room's setup the agent's launch needs: the room, its mode, the
tools its members picked and its folder. room_limits() turns it into RoleLimits, which
agents/claude/role_options.py enforces (CLI tool cut, deny rules and a PreToolUse hook).
Nothing here imports the rooms tool.
"""

import re
from dataclasses import dataclass, replace
from typing import Any

from claude_sessions.roles.limits import (
    ANY_MCP_TOOL,
    ASK_TOOL,
    ROOM_ALWAYS_REFUSED,
    ROOM_FALLBACK_LIMITS,
    RoleLimits,
)

FULL_TRUST = "full_trust"
SECURE = "secure"
READ_ONLY_AGENT = "read_only_agent"
CHAT_ONLY = "chat_only"
MODES = (FULL_TRUST, SECURE, READ_ONLY_AGENT, CHAT_ONLY)

NO_AGENT_WORDS = "No room agent in this room"
ROOM_ID_PATTERN = re.compile(r"[0-9a-f]{64}")
# How every room run's first prompt starts. A transcript is known as a room's by this
# (repos/room_sessions.py), so old words stay here if these ever change.
ROOM_AGENT_PROMPT_START = "[Signal room agent]"
ROOM_REQUEST_PROMPT_START = "[Signal room request]"
ROOM_PROMPT_STARTS = (ROOM_AGENT_PROMPT_START, ROOM_REQUEST_PROMPT_START)
# A room run's id, which the caller chooses (daemon/rooms).
RUN_ID_PATTERN = re.compile(r"[0-9a-f]{32}")

# Read-only agent: the CLI's tool set is cut to these, so Bash, Edit, Write, Agent and Task
# don't exist for it; READ_ONLY_REFUSED also denies them (and the web tools) by rule.
READ_ONLY_TOOLS = ("Read", "Glob", "Grep")
READ_ONLY_REFUSED = (
    "Agent",
    "Task",
    "Bash",
    "Edit",
    "Write",
    "NotebookEdit",
    "WebFetch",
    "WebSearch",
)
# Room full auto: the built-in tools a coding run needs. A list of what's allowed, since a list
# of what's refused falls behind with every CLI version. Left out on purpose: whatever outlives
# the run, reaches other sessions or the owner's account, or changes settings (SavePlugin,
# SendMessage, ListAgents, SendToProject, RemoteTrigger, PushNotification, the Cron tools,
# ScheduleWakeup, Workflow, Skill, the worktree and plan-mode tools), and AskUserQuestion: a
# peer could steer question cards to the owner.
FULL_AUTO_TOOLS = (
    *READ_ONLY_TOOLS,
    "Edit",
    "Write",
    "NotebookEdit",
    "Bash",
    "PowerShell",
    # Subagents; Task is the older name, which the CLI still reports.
    "Agent",
    "Task",
    # The to-do list, in its older and newer form.
    "TodoWrite",
    "TaskCreate",
    "TaskGet",
    "TaskList",
    "TaskUpdate",
    "WebFetch",
    "WebSearch",
    "ToolSearch",
)
# ToolSearch loads deferred MCP tool schemas; without it a picked MCP tool can't be called.
PICKED_EXTRA_TOOLS = ("ToolSearch",)
# The built-in tools members can pick (spec 7.8). "Shell" stands for both shells: the CLI
# offers PowerShell, not Bash, on Windows.
SHELL_PICK = "Shell"
SHELL_TOOLS = ("Bash", "PowerShell")
ROOM_BUILTIN_PICKS = (
    "Read",
    "Glob",
    "Grep",
    "Write",
    "Edit",
    SHELL_PICK,
    "WebFetch",
    "WebSearch",
    "Agent",
)

# One picked tool: a built-in name, "mcp__<server>__<tool>", or "mcp__<server>__*".
PICK_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,63}(__[A-Za-z0-9_-]{1,64}){0,2}(__\*)?")
MAX_PICKS = 64
MAX_SEPARATORS = 2


@dataclass(frozen=True)
class RoomPolicy:
    """What a room agent's launch needs from its room.

    Attributes:
        room: The room id, 64 lowercase hex characters.
        mode: One of MODES.
        picks: The tools the room picked (patterns as in RoleLimits.allowed).
        folder: The room folder, absolute and resolved; the agent's cwd.
        full_auto: Room full auto, turned on by this PC's owner for this room; for room agent
            turns and requests, Secure or Full trust only: FULL_AUTO_TOOLS and
            every MCP tool but the always-refused set run without asking, each call logged
            to the brief.
        may_ask: The run may put a question to the member who asked (lanes own and others).
    """

    room: str
    mode: str
    picks: tuple[str, ...]
    folder: str
    full_auto: bool = False
    may_ask: bool = False

    def to_record(self) -> dict[str, Any]:
        """The part stored on the agent's record (the room id is the record's room_origin)."""
        return {
            "mode": self.mode,
            "picks": list(self.picks),
            "folder": self.folder,
            "full_auto": self.full_auto,
            "may_ask": self.may_ask,
        }

    @classmethod
    def from_record(cls, room: str, data: Any) -> "RoomPolicy":
        """Rebuild a policy from to_record() output.

        Raises:
            ValueError: The room, mode, picks or folder is malformed.
        """
        if not isinstance(data, dict):
            raise ValueError("a room policy must be a JSON object")
        if not isinstance(room, str) or not ROOM_ID_PATTERN.fullmatch(room):
            raise ValueError("a room id is 64 lowercase hex characters")
        mode, folder = data.get("mode"), data.get("folder")
        if mode not in MODES:
            raise ValueError(f"unknown room mode {mode!r}")
        if not isinstance(folder, str) or not folder:
            raise ValueError("a room policy needs a folder")
        # Strictly True: anything else (a string, 1) is not full auto.
        full_auto = data.get("full_auto") is True
        picks = check_picks(data.get("picks", []))
        return cls(room, mode, picks, folder, full_auto, data.get("may_ask") is True)


def check_picks(value: Any) -> tuple[str, ...]:
    """Validate a room's picked tools.

    Raises:
        ValueError: Not a list, more than MAX_PICKS, or an item that isn't a tool pattern.
    """
    if not isinstance(value, list) or len(value) > MAX_PICKS:
        raise ValueError(f"picks must be a list of at most {MAX_PICKS} tool names")
    if any(isinstance(item, str) and "*" in item and not _is_one_server(item) for item in value):
        raise ValueError("* only stands for every tool of one named server: mcp__<server>__*")
    # The first token of PICK_PATTERN may hold "_", so cap the "__" separators here:
    # mcp__<server>__<tool> (or __*) has two.
    if not all(
        isinstance(item, str)
        and PICK_PATTERN.fullmatch(item)
        and item.count("__") <= MAX_SEPARATORS
        for item in value
    ):
        raise ValueError("every pick must be a tool name or mcp__<server>__<tool or *>")
    return tuple(value)


def _is_one_server(pick: str) -> bool:
    """Whether a pick with "*" names one server; "mcp__*" would be every server's every tool."""
    parts = pick.split("__")
    return len(parts) == 3 and parts[0] == "mcp" and bool(parts[1].strip("_")) and parts[2] == "*"


def room_limits(policy: RoomPolicy) -> RoleLimits:
    """The mode's limits (_mode_limits), plus the ask tool when the run may ask.

    It is allowed and built in, never approved by itself: every call reaches can_use_tool.

    Raises:
        ValueError: The mode is chat_only (no agent) or unknown.
    """
    limits = _mode_limits(policy)
    if not policy.may_ask:
        return limits
    return replace(
        limits,
        allowed=(*limits.allowed, ASK_TOOL),
        builtin_tools=(*limits.builtin_tools, ASK_TOOL),
    )


def _mode_limits(policy: RoomPolicy) -> RoleLimits:
    """The tool limits for a room agent in this policy's mode.

    Read-only agent: the three read tools only (picks are ignored, every MCP tool is out).
    Secure and Full trust: exactly the picks ("Shell" is both shells), plus ToolSearch when an
    MCP tool is picked, never the always-refused set and no built-in outside FULL_AUTO_TOOLS;
    with room full auto, FULL_AUTO_TOOLS and every MCP tool but the always-refused set (full
    auto is ignored in read-only).
    Subagents carry the same limits (subagent_refused stays None).

    Raises:
        ValueError: The mode is chat_only (no agent) or unknown.
    """
    if policy.mode == READ_ONLY_AGENT:
        return RoleLimits(
            allowed=READ_ONLY_TOOLS,
            refused=(*ROOM_ALWAYS_REFUSED, *READ_ONLY_REFUSED),
            auto_approved=READ_ONLY_TOOLS,
            builtin_tools=READ_ONLY_TOOLS,
        )
    if policy.mode in (SECURE, FULL_TRUST):
        if policy.full_auto:
            return RoleLimits(
                allowed=(*FULL_AUTO_TOOLS, ANY_MCP_TOOL),
                refused=ROOM_ALWAYS_REFUSED,
                builtin_tools=FULL_AUTO_TOOLS,
            )
        return _picked_limits(policy.picks)
    if policy.mode == CHAT_ONLY:
        raise ValueError(NO_AGENT_WORDS)
    raise ValueError(f"unknown room mode {policy.mode!r}")


def limits_of_room(policy: RoomPolicy | None) -> RoleLimits:
    """room_limits, failing closed: a missing or unusable policy allows nothing."""
    try:
        return room_limits(policy) if policy is not None else ROOM_FALLBACK_LIMITS
    except ValueError:
        return ROOM_FALLBACK_LIMITS


def _picked_limits(picks: tuple[str, ...]) -> RoleLimits:
    """Limits for the picked tools: the CLI is told its whole built-in set, never its default."""
    expanded = [
        tool
        for pick in picks
        for tool in (SHELL_TOOLS if pick == SHELL_PICK else (pick,))
        # A built-in outside full auto's list outlives the run or reaches past it.
        if tool.startswith("mcp__") or tool in FULL_AUTO_TOOLS
    ]
    builtins = [tool for tool in expanded if not tool.startswith("mcp__")]
    extra = PICKED_EXTRA_TOOLS if len(builtins) < len(expanded) else ()
    return RoleLimits(
        allowed=(*expanded, *extra),
        refused=ROOM_ALWAYS_REFUSED,
        auto_approved=tuple(_as_allow_rule(tool) for tool in expanded),
        builtin_tools=tuple(dict.fromkeys((*builtins, *extra))),
    )


def _as_allow_rule(pick: str) -> str:
    """A pick as a CLI allow rule: "mcp__x__*" becomes "mcp__x" (every tool of that server)."""
    return pick.removesuffix("__*")
