"""make_can_use_tool: the SDK's can_use_tool callback over the daemon's decider and asker.

The CLI calls can_use_tool only for tool calls its permission rules would
prompt for (allow rules and acceptEdits skip it). AskUserQuestion always
arrives here too, and is handled first, before any approval or full auto: its
questions go to the asker and the answers return as the tool's updated input,
so allowing it unanswered never happens (sdk-questions-commands.md items 1-3).
Every other call goes to the decider, which receives a ToolCall
(agents.adapter) with the CLI's own prompt sentence; this module turns its
answer into the SDK's result types.
"""

import logging
from typing import Any

from claude_agent_sdk import (
    CanUseTool,
    PermissionResult,
    PermissionResultAllow,
    PermissionResultDeny,
    ToolPermissionContext,
)

from claude_sessions.agents.adapter import QuestionAsker, ToolCall, ToolCallDecider
from claude_sessions.agents.claude.translate import answered_input, parse_questions
from claude_sessions.approvals import CallRefusedError
from claude_sessions.roles import ASK_TOOL

logger = logging.getLogger(__name__)

# Shown to Claude as the tool result when the owner says no or the dialog times out.
DENIED_MESSAGE = (
    "The owner declined this tool call (or didn't answer in time). Don't retry it; "
    "carry on without it or explain what you need it for."
)


def make_can_use_tool(decide: ToolCallDecider, ask: QuestionAsker) -> CanUseTool:
    """Build the can_use_tool callback for one session.

    Args:
        decide: Decides each call; it owns any timeout.
        ask: Asks the owner an AskUserQuestion call's questions; it owns any timeout.

    Returns:
        A callback returning PermissionResultAllow (input unchanged, or for a
        question, the input with the answers) or PermissionResultDeny (without
        interrupting the turn). A decider that raises denies the call; an asker
        that raises skips the question.
    """

    async def can_use_tool(
        tool_name: str, tool_input: dict[str, Any], context: ToolPermissionContext
    ) -> PermissionResult:
        if tool_name == ASK_TOOL:
            return await _answer_questions(ask, tool_input, context)
        call = ToolCall(tool_name, tool_input, context.title)
        try:
            is_allowed = await decide(call)
        except CallRefusedError as refusal:
            return PermissionResultDeny(message=str(refusal))
        except Exception:
            # Fail closed: Claude is told no and the turn carries on.
            logger.exception("Deciding %s failed; denying it", tool_name)
            is_allowed = False
        if is_allowed:
            return PermissionResultAllow()
        return PermissionResultDeny(message=DENIED_MESSAGE)

    return can_use_tool


async def _answer_questions(
    ask: QuestionAsker, tool_input: dict[str, Any], context: ToolPermissionContext
) -> PermissionResultAllow:
    """Ask an AskUserQuestion call's questions; a skip is an empty answers map, not a deny.

    A deny would also stop the tool, but it would be counted among the turn's
    permission denials, which are for approvals (sdk-questions-commands.md item 3).
    """
    answers = None
    if context.agent_id is not None:
        # Subagents can't use AskUserQuestion (item 4), so this is unexpected: skip it.
        logger.warning("Subagent %s asked a question; skipping it", context.agent_id)
    else:
        try:
            answers = await ask(parse_questions(tool_input))
        except Exception:
            logger.exception("Asking the owner failed; the question counts as skipped")
    return PermissionResultAllow(updated_input=answered_input(tool_input, answers))
