"""Role limits as built into the SDK options: main can't use write, shell or unlisted tools (D5).

Each row runs a tool call through the built options in the CLI's order: the
disallowed_tools deny rules, then the PreToolUse hook, then the flag settings'
ask rules, then allow rules (allowed_tools plus the local settings' allows),
then can_use_tool (the approval gate, which full auto answers with Allow at
once). A refused call never reaches the gate, so full auto can't let it
through; an asked call always does, whatever allows it. The CLI's own
read-only defaults (Read in the repo needs no dialog) aren't modelled.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from claude_agent_sdk import ClaudeAgentOptions, PermissionResultAllow, ToolPermissionContext

from claude_sessions.agents import LaunchSpec, Question, ToolCall
from claude_sessions.agents.claude import build_options, make_can_use_tool

SESSION_ID = "11111111-1111-4111-8111-111111111111"
REFUSED, AUTO_APPROVED = "refused", "auto approved"
# What the gate decides: Allow under full auto, else the owner's dialog (denied by the fake).
ALLOWED, OWNER_ASKED = "allowed", "owner asked"
# Stands in for a call whose hook input can't be read (the hook gets None).
MALFORMED_CALL = "<malformed>"
ANSWER_APPROVAL = "mcp__sessions__answer_approval"
ANSWER_QUESTION = "mcp__sessions__answer_question"
OWNER_ANSWERS = [ANSWER_APPROVAL, ANSWER_QUESTION]
SCHEDULER_TOOLS = ["mcp__scheduler__schedule_add", "mcp__scheduler__schedule_list"]
# Main's scheduler tools that can't be undone or start work now: the owner's dialog.
SCHEDULER_ASKED = ["mcp__scheduler__schedule_delete", "mcp__scheduler__schedule_run"]
OLD_SESSION_TOOLS = [
    f"mcp__sessions__{tool}"
    for tool in ("start_session", "send_to_session", "resume_session", "stop_session")
]
# The plain tool/server allow rules of .claude/settings.local.json; managed sessions load it.
# That file is gitignored and owner-edited, so this is a snapshot: update it whenever the
# file's allows change. (Its PowerShell(...) pattern rule and the deny rules aren't modelled.)
LOCAL_ALLOW_RULES = (
    "mcp__browser",
    "Bash",
    "PowerShell",
    "Edit",
    "Write",
    "NotebookEdit",
    "WebFetch",
    "WebSearch",
    "Agent",
    "mcp__sessions",
    "mcp__rcs__rcs_notify",
)


def _rule_covers(rule: str, tool_name: str) -> bool:
    """Whether a CLI permission rule covers tool_name: an exact name, or "mcp__<server>"."""
    is_server_rule = rule.startswith("mcp__") and rule.count("__") == 1
    return tool_name == rule or (is_server_rule and tool_name.startswith(f"{rule}__"))


async def _decide_tool_call(
    options: ClaudeAgentOptions, tool_name: str, agent_id: str | None = None
) -> str:
    """What happens to a call of tool_name under options: deny, hook, ask, allow, then gate."""
    if any(_rule_covers(rule, tool_name) for rule in options.disallowed_tools):
        return REFUSED
    for matcher in (options.hooks or {}).get("PreToolUse", []):
        for hook in matcher.hooks:
            hook_input: Any = {"hook_event_name": "PreToolUse", "tool_name": tool_name}
            if agent_id is not None:  # Only a subagent's calls carry a non-blank agent_id.
                hook_input["agent_id"] = agent_id
            if tool_name == MALFORMED_CALL:
                hook_input = None
            output = await hook(hook_input, None, {"signal": None})
            if output.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
                return REFUSED
    ask_rules = json.loads(options.settings)["permissions"].get("ask", [])
    allow_rules = [*options.allowed_tools, *LOCAL_ALLOW_RULES]
    is_asked = any(_rule_covers(rule, tool_name) for rule in ask_rules)
    if not is_asked and any(_rule_covers(rule, tool_name) for rule in allow_rules):
        return AUTO_APPROVED
    result = await options.can_use_tool(tool_name, {}, ToolPermissionContext())
    return ALLOWED if isinstance(result, PermissionResultAllow) else OWNER_ASKED


def _options(role: str, is_full_auto: bool) -> ClaudeAgentOptions:
    """Options for an agent of role; the gate allows everything under full auto, else denies."""

    async def gate(call: ToolCall) -> bool:
        return is_full_auto

    async def ask(questions: tuple[Question, ...]) -> None:
        return None  # Skipped.

    spec = LaunchSpec(Path.cwd(), None, "default", session_id=SESSION_ID, role=role, agent_id="m-1")
    return build_options(spec, make_can_use_tool(gate, ask))


MAIN_REFUSED = [
    "Edit",
    "Write",
    "Task",
    "Bash",
    "PowerShell",
    # MCP tools outside main's list, even ones a settings file allows outright.
    "mcp__browser__navigate",
    "mcp__rcs__rcs_send",
    "mcp__whiteboard__board_draw",
    # A server whose name only starts with one of main's servers.
    "mcp__brief__evil__tool",
]
MAIN_AUTO = [
    "mcp__sessions__create_manager",
    "mcp__sessions__list_tree",
    "mcp__audiohub__notify",
    "mcp__rcs__rcs_notify",
    "mcp__brief__brief_log",
    "mcp__sessions__wait_for",
    # Tier 1 (direct) and tier 2 (one-off subagent) tools.
    "Agent",
    "mcp__sleepmode__sleep_mode_on",
    "mcp__audiohub__music_play",
    "mcp__whiteboard__board_todo_show",
    "mcp__calendar__calendar_agenda",
    # Main schedules what the owner asks for (spec 7.18).
    *SCHEDULER_TOOLS,
]
# Reach the gate: ask rules (beating the local "mcp__sessions" allow) or no rule at all.
MAIN_GATED = [
    "Read", "Glob", "Grep", "ToolSearch", *OWNER_ANSWERS, *OLD_SESSION_TOOLS, *SCHEDULER_ASKED
]  # fmt: skip
# What main's subagents never call: the sessions and scheduler servers, owner answers, Agent.
SUBAGENT_REFUSED = [
    "Task",
    "mcp__sessions__create_manager",
    *SCHEDULER_TOOLS,
    *OWNER_ANSWERS,
    "Agent",
]
# Rows: role, caller ("self": the session's own thread, "sub": one of its subagents), tool,
# full auto, expected.
ROWS = [
    *(("main", "self", tool, auto, REFUSED) for tool in MAIN_REFUSED for auto in (True, False)),
    *(("main", "self", t, auto, AUTO_APPROVED) for t in MAIN_AUTO for auto in (True, False)),
    *(("main", "self", tool, True, ALLOWED) for tool in MAIN_GATED),
    *(("main", "self", tool, False, OWNER_ASKED) for tool in MAIN_GATED),
    # A blank agent_id or unreadable hook input counts as main's own thread: refused.
    *(("main", "blank", tool, False, REFUSED) for tool in ("Edit", "Bash")),
    ("main", "self", MALFORMED_CALL, False, REFUSED),
    # Main's subagents have the normal tools and the local allows, minus main's own servers.
    *(("main", "sub", tool, False, AUTO_APPROVED) for tool in ("Edit", "Bash")),
    ("main", "sub", "mcp__browser__navigate", False, AUTO_APPROVED),
    ("main", "sub", "mcp__whiteboard__board_draw", False, OWNER_ASKED),
    *(("main", "sub", tool, auto, REFUSED) for tool in SUBAGENT_REFUSED for auto in (True, False)),
    # Managers and adopted sessions keep the owner's normal tools and rules.
    # A tool the local settings don't allow reaches the gate: full auto allows, else owner asked.
    ("manager", "self", "mcp__rcs__rcs_send", True, ALLOWED),
    ("manager", "self", "mcp__rcs__rcs_send", False, OWNER_ASKED),
    ("manager", "self", "Edit", False, AUTO_APPROVED),
    ("manager", "self", "mcp__browser__navigate", True, AUTO_APPROVED),
    ("adopted", "self", "mcp__sessions__start_session", False, AUTO_APPROVED),
    ("manager", "self", "mcp__sessions__wait_for", False, AUTO_APPROVED),
    # Only main relays the owner's answers, even under full auto, and not through a subagent.
    *((r, "self", t, True, REFUSED) for r in ("manager", "adopted") for t in OWNER_ANSWERS),
    ("manager", "sub", ANSWER_APPROVAL, True, REFUSED),
    # Only main uses the scheduler's tools; an agent's waits go through wait_for (D14).
    *((r, "self", t, True, REFUSED) for r in ("manager", "adopted") for t in SCHEDULER_TOOLS),
    # The server-wide deny covers only the server named exactly "scheduler".
    ("manager", "self", "mcp__scheduler2__x", False, OWNER_ASKED),
]


@pytest.mark.parametrize(("role", "caller", "tool", "is_full_auto", "expected"), ROWS)
@pytest.mark.asyncio
async def test_role_tool_limits(
    role: str, caller: str, tool: str, is_full_auto: bool, expected: str
) -> None:
    options = _options(role, is_full_auto)
    agent_id = {"sub": "sub-1", "blank": ""}.get(caller)

    assert await _decide_tool_call(options, tool, agent_id) == expected


def test_main_and_managers_get_their_role_prompt_appended_to_claude_codes() -> None:
    main_prompt = _options("main", False).system_prompt
    manager_prompt = _options("manager", False).system_prompt
    adopted_prompt = _options("adopted", False).system_prompt

    assert main_prompt["preset"] == manager_prompt["preset"] == "claude_code"
    assert "answer_approval" in main_prompt["append"] and "`m-1`" in main_prompt["append"]
    assert "sessions land m-1" in manager_prompt["append"]
    assert adopted_prompt == {"type": "preset", "preset": "claude_code"}


def test_main_is_named_in_its_env_and_its_approval_answers_always_ask_the_owner() -> None:
    main = _options("main", False)
    manager = _options("manager", False)

    assert (main.env["SIGNAL_AGENT_ROLE"], main.env["SIGNAL_AGENT_ID"]) == ("main", "m-1")
    assert manager.env["SIGNAL_AGENT_ROLE"] == "manager"
    # An ask rule beats the local settings' "mcp__sessions" allow; no allow of main's covers it.
    asked = [*OWNER_ANSWERS, *OLD_SESSION_TOOLS, *SCHEDULER_ASKED]
    assert json.loads(main.settings)["permissions"]["ask"] == asked
    assert "mcp__sessions__create_manager" in main.allowed_tools
    assert not any(rule in ("mcp__sessions", *OWNER_ANSWERS) for rule in main.allowed_tools)
    # AskUserQuestion is offered to main but allowed by no rule, so every ask reaches the gate.
    # Main's limits are the hook's alone: a CLI tool cut or deny rules would bind its subagents.
    assert main.tools is None and not main.disallowed_tools
    assert manager.tools is None and "AskUserQuestion" not in main.allowed_tools
