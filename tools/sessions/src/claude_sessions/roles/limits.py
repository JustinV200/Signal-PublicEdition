"""Role tool limits: which tools main and managers may call (plan D5, refdocs/agents/managing.md).

Main picks the lightest tier that fits: one direct tool call, a one-off subagent, or a
manager. So its own thread is an allow-list enforced by a PreToolUse hook (read tools, the
ask tool, Agent, its MCP list and MAIN_DIRECT_TOOLS), and everything that writes files or
runs commands is refused there. It is the hook, not CLI deny rules or a CLI tool cut, because
those are session-wide and would bind main's subagents too; they get the normal tools minus
MAIN_SUBAGENT_REFUSED. Managers do the work and keep the owner's normal tools, as do adopted
and plain sessions; none of those may call answer_approval or answer_question, which are
main's alone, or the scheduler's MCP tools: main schedules for the owner, and every other
agent's waits go through the sessions daemon (wait_for), which sets the owner itself (spec
7.18, D14).

agents/claude/role_options.py turns these into SDK options: `refused` becomes
disallowed_tools (CLI deny rules, which beat every allow rule and every
permission mode, so the approval gate and full auto never see the call),
`allowed` and `subagent_refused` a PreToolUse hook that denies anything else, `builtin_tools`
the CLI's base tool set, `owner_asked` ask rules (which beat allow rules, so the
owner's dialog always shows) and `auto_approved` allowed_tools (no dialog).
Tool names are Claude Code's; see tool_matches for the `allowed` patterns.
"""

from dataclasses import dataclass

# The `allowed` pattern for every MCP tool. No room pick can spell it (PICK_PATTERN).
ANY_MCP_TOOL = "mcp__*__*"

MAIN_ROLE = "main"
MANAGER_ROLE = "manager"
# A builder or reviewer Signal starts for a manager (daemon.helpers). The reviewer's name is
# only a launch role, so its limits differ; its record says "helper".
HELPER_ROLE = "helper"
REVIEWER_HELPER_ROLE = "helper_reviewer"
HELPER_ROLES = (HELPER_ROLE, REVIEWER_HELPER_ROLE)

# Main relays the owner's chat answer to a manager's approval with this. Only main may call
# it, and each call shows the owner an Allow/Deny of its own (unless full auto is on),
# since a manager's output could talk main into answering.
ANSWER_APPROVAL_TOOL = "mcp__sessions__answer_approval"
# Main relays the owner's text or voice answer to a manager's question with this; guarded
# exactly like answer_approval (plan D8).
ANSWER_QUESTION_TOOL = "mcp__sessions__answer_question"
# Claude Code's ask tool. Main asks the owner with it like a manager does (spec 7.5a); it is in
# no allow list, so every call reaches can_use_tool and becomes a question (plan D8).
ASK_TOOL = "AskUserQuestion"
# Main's relays of the owner's answers; every other role is denied them.
OWNER_ANSWER_TOOLS = (ANSWER_APPROVAL_TOOL, ANSWER_QUESTION_TOOL)
# The scheduler's MCP server (tools/scheduler): main's alone. As a CLI rule, a bare
# "mcp__<server>" covers every tool of that server.
SCHEDULER_SERVER = "mcp__scheduler"

# The MCP tools main may call at all; tool_matches reads "mcp__<server>__*" as every tool
# of exactly that server.
MAIN_MCP_TOOLS = (
    "mcp__sessions__*",
    "mcp__audiohub__notify",
    "mcp__rcs__rcs_notify",
    "mcp__brief__*",
    f"{SCHEDULER_SERVER}__*",
)

# The CLI allow rules for the tools main uses without a dialog (a bare "mcp__<server>"
# allows every tool of that server). The sessions tools are listed one by one, without
# answer_approval and answer_question: the agent-tree tools main works through (d06b) and
# the read-only listings it uses to pick a repo or check a session. The older session
# tools that drive sessions outside the agent tree stay callable but ask the owner
# (MAIN_OWNER_ASKED).
MAIN_AUTO_APPROVED = (
    *(
        f"mcp__sessions__{tool}"
        for tool in (
            "list_tree",
            "create_manager",
            "message_agent",
            "stop_and_send",
            "compact_agent",
            "clear_agent",
            "remove_manager",
            "list_live_sessions",
            "adopt_session",
            "report_progress",
            "wait_for",
            "cancel_wait",
            "list_repos",
            "list_sessions",
            "session_status",
            "list_managed_sessions",
        )
    ),
    "mcp__audiohub__notify",
    "mcp__rcs__rcs_notify",
    "mcp__brief",
    # The scheduler's tools: main schedules what the owner asks for; each add or edit is
    # logged to the brief by the scheduler itself. Delete and run ask (MAIN_OWNER_ASKED),
    # unless local full auto is on: then they run at once and are logged to the brief.
    SCHEDULER_SERVER,
)

# The CLI ask rules for main: answer_approval and answer_question, the older session
# tools that drive sessions outside the agent tree (main's jobs go to managers, D5), and
# the scheduler's delete (can't be undone, isn't logged) and run (starts work now), so a
# prompt-injected main can't wipe or trigger schedules silently (under local full auto they
# are allowed with a brief entry, like every other ask rule). Ask rules beat allow rules,
# such as .claude/settings.local.json's "mcp__sessions" and main's SCHEDULER_SERVER.
MAIN_OWNER_ASKED = (
    *OWNER_ANSWER_TOOLS,
    *(
        f"mcp__sessions__{tool}"
        for tool in ("start_session", "send_to_session", "resume_session", "stop_session")
    ),
    *(f"{SCHEDULER_SERVER}__{tool}" for tool in ("schedule_delete", "schedule_run")),
)

# Read-only built-ins. ToolSearch loads deferred MCP tool schemas; without it main
# couldn't call its MCP tools at all.
MAIN_READ_TOOLS = ("Read", "Glob", "Grep", "ToolSearch")
# Main's own built-in tools: its read tools and the ask tool.
MAIN_BUILTIN_TOOLS = (*MAIN_READ_TOOLS, ASK_TOOL)
# Tier 1 (refdocs/agents/managing.md): one-call tools main runs itself; none edit files.
MAIN_DIRECT_TOOLS = (
    "mcp__sleepmode__sleep_mode_on",
    "mcp__sleepmode__sleep_mode_off",
    "mcp__sleepmode__sleep_mode_status",
    "mcp__audiohub__music_play",
    "mcp__audiohub__music_pause",
    "mcp__audiohub__music_next",
    "mcp__audiohub__music_previous",
    "mcp__audiohub__music_now_playing",
    "mcp__audiohub__music_queue",
    "mcp__audiohub__music_set_volume",
    "mcp__audiohub__music_search_and_play",
    "mcp__audiohub__music_play_liked",
    "mcp__whiteboard__board_todo_show",
    "mcp__whiteboard__board_todo_hide",
    "mcp__whiteboard__board_todo_sync",
    "mcp__whiteboard__board_look",
    "mcp__calendar__calendar_agenda",
    "mcp__rooms__room_list",
    "mcp__rooms__room_read",
)
# Tier 2: main's subagent tool (Task is its older name; only main's subagents are refused it).
SUBAGENT_TOOLS = ("Agent", "Task")
# What main's subagents may never call: the sessions and scheduler servers (their MCP server
# sees main's SIGNAL_AGENT_ROLE, so a subagent call would act as main), the owner-answer
# relays, and nested subagents.
MAIN_SUBAGENT_REFUSED = ("mcp__sessions", SCHEDULER_SERVER, *OWNER_ANSWER_TOOLS, *SUBAGENT_TOOLS)


@dataclass(frozen=True)
class RoleLimits:
    """One role's tool limits.

    Attributes:
        allowed: Patterns of the only tools the role may call, or None for no limit.
        refused: CLI deny rules (exact names, or "mcp__<server>" for all its tools):
            always refused, whatever settings or full auto say.
        auto_approved: CLI allow rules for tools that run without the owner's dialog.
        owner_asked: CLI ask rules: these always show the owner's dialog, whatever allows them.
        builtin_tools: The CLI's whole built-in tool set, or None for its default.
        subagent_refused: Rules (as in `refused`) for tools a subagent of the session may
            never call, everything else being allowed; None: a subagent has the session's
            own limits.
    """

    allowed: tuple[str, ...] | None = None
    refused: tuple[str, ...] = ()
    auto_approved: tuple[str, ...] = ()
    owner_asked: tuple[str, ...] = ()
    builtin_tools: tuple[str, ...] | None = None
    subagent_refused: tuple[str, ...] | None = None

    def is_allowed(self, tool_name: str) -> bool:
        """Whether the role may call tool_name at all (before any permission rule or dialog)."""
        if any(_rule_covers(rule, tool_name) for rule in self.refused):
            return False
        if self.allowed is None:
            return True
        return any(tool_matches(tool_name, pattern) for pattern in self.allowed)

    def is_auto_approved(self, tool_name: str) -> bool:
        """Whether tool_name runs without the owner's dialog: an `auto_approved` rule covers
        it and no `owner_asked` one does (an ask rule beats every allow rule)."""
        if any(_rule_covers(rule, tool_name) for rule in self.owner_asked):
            return False
        return any(_rule_covers(rule, tool_name) for rule in self.auto_approved)

    def is_allowed_for(self, tool_name: str, *, is_subagent: bool) -> bool:
        """Whether the role's session may call tool_name from its own thread or a subagent.

        In a subagent with subagent_refused set: allowed unless a subagent_refused rule
        covers it (refused still applies). Otherwise: is_allowed(tool_name).
        """
        if not is_subagent or self.subagent_refused is None:
            return self.is_allowed(tool_name)
        rules = (*self.refused, *self.subagent_refused)
        return not any(_rule_covers(rule, tool_name) for rule in rules)


def tool_matches(tool_name: str, pattern: str) -> bool:
    """Whether tool_name matches an `allowed` pattern.

    A pattern is an exact tool name, ANY_MCP_TOOL, or "mcp__<server>__*" for every tool of
    exactly that server. A plain prefix match isn't enough: "mcp__brief__*"
    would also match a server named "brief__x" ("mcp__brief__x__tool").
    """
    if pattern == ANY_MCP_TOOL:
        return tool_name.startswith("mcp__")
    if not pattern.endswith("__*"):
        return tool_name == pattern
    parts = tool_name.split("__")
    return len(parts) == 3 and pattern == f"{parts[0]}__{parts[1]}__*"


def _rule_covers(rule: str, tool_name: str) -> bool:
    """Whether a CLI rule covers tool_name: the exact name, or "mcp__<server>" for its tools."""
    is_server_rule = rule.startswith("mcp__") and rule.count("__") == 1
    return tool_name == rule or (is_server_rule and tool_name.startswith(f"{rule}__"))


MAIN_LIMITS = RoleLimits(
    allowed=(*MAIN_BUILTIN_TOOLS, "Agent", *MAIN_MCP_TOOLS, *MAIN_DIRECT_TOOLS),
    refused=(),
    auto_approved=(*MAIN_AUTO_APPROVED, *MAIN_DIRECT_TOOLS, "Agent"),
    owner_asked=MAIN_OWNER_ASKED,
    builtin_tools=None,
    subagent_refused=MAIN_SUBAGENT_REFUSED,
)
# Every other role keeps the owner's normal tools, except answer_approval, answer_question
# and the scheduler's tools: a deny rule beats .claude/settings.local.json's
# "mcp__sessions" allow (and any allow of the scheduler), and covers the session's
# subagents too.
OTHER_LIMITS = RoleLimits(refused=(*OWNER_ANSWER_TOOLS, SCHEDULER_SERVER))
# A helper has a manager's tools without the sessions server, and starts no agents of its
# own: a subagent's model would escape the reviewer rule.
HELPER_LIMITS = RoleLimits(
    refused=(*OTHER_LIMITS.refused, "mcp__sessions", "Workflow", *SUBAGENT_TOOLS)
)
# A reviewer changes no file. It keeps the shell, for tests.
REVIEWER_HELPER_LIMITS = RoleLimits(
    refused=(*HELPER_LIMITS.refused, "Edit", "Write", "NotebookEdit")
)

# Room agents (spec 7.7a, 7.8): their real limits depend on the room's mode (room_limits.py).
ROOM_AGENT_ROLE = "room_agent"
# One request from another member's room agent, run here (daemon/rooms). Its tool
# limits come from its stored policy like a room agent's.
ROOM_REQUEST_ROLE = "room_request"
ROOM_ROLES = (ROOM_AGENT_ROLE, ROOM_REQUEST_ROLE)
# No room pick can lift these: the sessions and scheduler servers, the owner-answer relays,
# the desktop tools (room requests never reach those, spec 7.19) and the CLI's question about
# a host a sandboxed command wants to reach, which isn't a tool.
ROOM_ALWAYS_REFUSED = (
    "mcp__sessions",
    SCHEDULER_SERVER,
    *OWNER_ANSWER_TOOLS,
    "mcp__desktop",
    "mcp__analysis-chamber",
    "mcp__rooms",
    "SandboxNetworkAccess",
    # These reach the owner's other sessions or leave work behind after the run.
    "SendMessage",
    "ListAgents",
    "RemoteTrigger",
    "CronCreate",
    "CronDelete",
    "ScheduleWakeup",
    "Workflow",
)
# A room agent launched without a policy can call nothing (fail closed).
ROOM_FALLBACK_LIMITS = RoleLimits(allowed=(), refused=ROOM_ALWAYS_REFUSED, builtin_tools=())


def limits_for(role: str | None) -> RoleLimits:
    """The tool limits for a role.

    Args:
        role: "main", "manager", "adopted", a room role (fail-closed fallback), or None.

    Returns:
        MAIN_LIMITS for main, the helper limits for helpers; OTHER_LIMITS for every other role.
    """
    if role in ROOM_ROLES:
        return ROOM_FALLBACK_LIMITS
    by_role = {
        MAIN_ROLE: MAIN_LIMITS,
        HELPER_ROLE: HELPER_LIMITS,
        REVIEWER_HELPER_ROLE: REVIEWER_HELPER_LIMITS,
    }
    return by_role.get(role or "", OTHER_LIMITS)
