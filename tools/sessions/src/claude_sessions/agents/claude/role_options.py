"""role_options: a role's prompt and tool limits (claude_sessions.roles) as SDK option fields.

build_options (options.py) merges these into a session's ClaudeAgentOptions.
For main they enforce plan D5 at the SDK, not just in the prompt. Its limits are a
PreToolUse hook (it acts before the approval gate, so full auto can't lift it): on main's
own thread it denies any tool outside main's allow-list, which covers the MCP tools a
settings file allows (the browser, mail) and tools added later; in main's subagents (the
hook input carries an agent_id only there) it denies just RoleLimits.subagent_refused, so
they have the normal tools minus the sessions and scheduler servers, the owner-answer
tools and nested Agent. There are no CLI deny rules or tool cut for main: they are
session-wide and would bind the subagents too. Main's ask rules (RoleLimits.owner_asked) go
into the flag settings, which options.py builds. The hook fails closed: an error in it
or input it can't read denies the call (a hook timeout is still a fail-open path).
"""

import logging
from collections.abc import Mapping
from typing import Any

from claude_agent_sdk import HookContext, HookInput, HookJSONOutput, HookMatcher
from claude_agent_sdk.types import SystemPromptPreset

from claude_sessions.agents.adapter import CallLogger, ToolCall
from claude_sessions.agents.claude.rooms.room_calls import room_input_refusal
from claude_sessions.roles import (
    READ_ONLY_AGENT,
    ROOM_ROLES,
    RoleLimits,
    RoomPolicy,
    limits_for,
    limits_of_room,
    role_prompt,
)

logger = logging.getLogger(__name__)

# Shown to the agent when the hook refuses a tool.
REFUSED_REASON = (
    "Main never does work itself: {tool} isn't one of its tools. "
    "Hand the job to a subagent or a manager (create_manager or message_agent) instead."
)
# Shown to a subagent of main when the hook refuses a tool.
REFUSED_IN_SUBAGENT_REASON = "Main's subagents can't use {tool}: report back to main instead."
# Shown to a room agent when the hook refuses a tool.
ROOM_TOOL_REFUSED_REASON = "This room's mode doesn't allow {tool}."
ROOM_UNRECORDED_REASON = "{tool} couldn't be recorded, so it wasn't run."


def role_option_fields(
    role: str | None,
    agent_id: str | None,
    room: RoomPolicy | None = None,
    log_call: CallLogger | None = None,
    listed: str = "",
    *,
    instructions: str | None = None,
) -> dict[str, Any]:
    """The ClaudeAgentOptions fields that depend on the agent's role.

    Args:
        role: "main", "manager", "adopted", "room_agent", "room_request", or None.
        agent_id: The agent's managed id, for its prompt.
        room: A room agent's policy (mode, picks, folder); None for any other role.
        log_call: Records the calls room full auto allows; without it they are refused.
        listed: What the agent is told of the owner's read-only commands; no room's agent is.
        instructions: LaunchSpec.instructions, for a named manager's prompt.

    Returns:
        system_prompt, tools (None: the CLI's default set), allowed_tools,
        disallowed_tools and hooks (None when the role has no allow-list).
    """
    if role in ROOM_ROLES:
        return _room_fields(role, room, agent_id, log_call)
    limits = limits_for(role)
    builtin_tools = limits.builtin_tools
    about = "\n\n".join(filter(None, (role_prompt(role, agent_id, instructions), listed)))
    return {
        "system_prompt": _system_prompt(about),
        "tools": None if builtin_tools is None else list(builtin_tools),
        "allowed_tools": list(limits.auto_approved),
        "disallowed_tools": list(limits.refused),
        "hooks": _limit_hooks(limits),
    }


def _room_fields(
    role: str, room: RoomPolicy | None, agent_id: str | None, log_call: CallLogger | None
) -> dict[str, Any]:
    """A room agent's option fields: the mode's tool cut and deny rules, and the folder hook.

    A missing or unusable policy (no room, chat only) falls back to calling nothing.
    """
    limits = limits_of_room(room)
    builtin_tools = limits.builtin_tools
    return {
        # Other members steer every room role, so it loads no settings files: not the room
        # folder's (synced from them: hooks, .mcp.json, skills, CLAUDE.md), and not the owner's
        # (private CLAUDE.md, skills, hooks, plugins). Its guards are all passed in code: this
        # tool cut and hook, and the flag settings (options.py).
        "setting_sources": [],
        # Second layer behind the escaping in signal_untrusted: the CLI expands no @path,
        # @server:resource, ultrathink or /command in what other members wrote.
        "verbatim_prompts": True,
        "system_prompt": _system_prompt(role_prompt(role, agent_id)),
        "tools": None if builtin_tools is None else list(builtin_tools),
        "allowed_tools": list(limits.auto_approved),
        "disallowed_tools": list(limits.refused),
        "hooks": _room_hooks(limits, room, log_call),
    }


def _room_hooks(
    limits: RoleLimits, room: RoomPolicy | None, log_call: CallLogger | None
) -> dict[str, list[HookMatcher]]:
    """A PreToolUse hook: deny unless the mode allows the tool and its input, and, under room
    full auto, the call could be recorded."""
    folder = room.folder if room is not None else ""
    is_recorded = room is not None and room.full_auto and room.mode != READ_ONLY_AGENT

    async def refuse_outside_room(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        tool_name, reason = "", ROOM_TOOL_REFUSED_REASON
        try:
            if isinstance(hook_input, Mapping):
                tool_name = str(hook_input.get("tool_name", ""))
                if limits.is_allowed(tool_name):
                    tool_input = hook_input["tool_input"]
                    refusal = room_input_refusal(tool_name, tool_input, folder)
                    if refusal is None and is_recorded:
                        # This hook sees every call; many never reach the approval step.
                        reason = ROOM_UNRECORDED_REASON
                        log_call(ToolCall(tool_name, tool_input, None))
                    if refusal is None:
                        return {}
                    reason = refusal
        except Exception:
            # Fail closed, like _limit_hooks: an unreadable call is refused.
            logger.exception("Room limit hook failed; denying %s", tool_name)
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason.format(tool=tool_name),
            }
        }

    # "block": picked tools are pre-approved, so a hook that failed must not let them run.
    hook = HookMatcher(matcher=None, hooks=[refuse_outside_room], on_failure="block")
    return {"PreToolUse": [hook]}


def _system_prompt(append: str | None) -> SystemPromptPreset:
    """Claude Code's own prompt, plus the role's text when it has one."""
    # Without a preset the SDK passes `--system-prompt ""`, which drops Claude Code's
    # own system prompt; the preset with no append keeps the CLI's default.
    preset: SystemPromptPreset = {"type": "preset", "preset": "claude_code"}
    if append:
        preset["append"] = append
    return preset


def _limit_hooks(limits: RoleLimits) -> dict[str, list[HookMatcher]] | None:
    """A PreToolUse hook denying tools outside limits.allowed, or None when nothing is limited."""
    if limits.allowed is None:
        return None

    async def refuse_unlisted(
        hook_input: HookInput, tool_use_id: str | None, context: HookContext
    ) -> HookJSONOutput:
        tool_name, is_subagent = "", False
        try:
            # agent_id is set only inside a subagent; a missing, blank or unreadable one is
            # the session's own thread, the stricter side for main.
            if isinstance(hook_input, Mapping):
                tool_name = str(hook_input.get("tool_name", ""))
                is_subagent = bool(hook_input.get("agent_id"))
            if limits.is_allowed_for(tool_name, is_subagent=is_subagent):
                # No decision: the normal rules and the approval gate decide, as for any session.
                return {}
        except Exception:
            # Fail closed: this hook is main's only write/shell limit. A hook timeout is
            # still a fail-open path (the CLI continues without a decision).
            logger.exception("Role limit hook failed; denying %s", tool_name)
        reason = REFUSED_IN_SUBAGENT_REASON if is_subagent else REFUSED_REASON
        return {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason.format(tool=tool_name),
            }
        }

    return {"PreToolUse": [HookMatcher(matcher=None, hooks=[refuse_unlisted])]}
