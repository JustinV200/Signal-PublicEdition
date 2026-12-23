"""relay_owner_answer: the guards main's answer tools share (answer_approval, answer_question).

These tools are prompt-injection targets: a manager's output could tell main
to approve something or answer a question for the owner. The cheap guards here:
only main may call them (the role in the environment the daemon gave main's
CLI, roles.env), each needs a short quote of what the owner said, and every
call is logged at warning level with its arguments, the quote and the outcome
(stderr), so it can be audited. Main's calls also show the owner an
Allow/Deny of their own (roles.limits). TODO: the stronger provenance check
in mcp/README.md waits on the owner's decision.
"""

import logging
import os
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from claude_sessions.mcp.tools.common import DaemonCall, call_json
from claude_sessions.roles import is_main_env

logger = logging.getLogger(__name__)

# Enough for "yes, let it push" and a little more; not room for a pasted manager message.
MAX_USER_SAID_CHARS = 200


async def relay_owner_answer(
    call_daemon: DaemonCall, op: str, args: dict[str, Any], user_said: str
) -> str:
    """Check the guards, send the owner's answer to the daemon and log it, refused or not.

    Args:
        call_daemon: Sends one request to the (running) daemon.
        op: The daemon op ("approve", "answer_question").
        args: Its arguments.
        user_said: The model's quote of what the owner said.

    Returns:
        The daemon's reply as JSON text.

    Raises:
        ToolError: This isn't main's MCP server, user_said is blank or too long,
            or the daemon refused.
    """
    quote = user_said.strip()
    outcome = "failed"
    try:
        _check_guards(quote)
        outcome = await call_json(call_daemon, op, args)
    except ToolError as error:
        outcome = f"refused: {error}"
        raise
    finally:
        # Warning, not info: an agent answering for the owner should show at the default
        # level. %r on the arguments too: they are model-supplied and could carry newlines.
        logger.warning("%s %r user_said=%r -> %s", op, args, quote, outcome)
    return outcome


def _check_guards(quote: str) -> None:
    """Refuse unless this is main's MCP server and quote is a short, non-blank quote.

    Raises:
        ToolError: Why the answer is refused.
    """
    if not is_main_env(os.environ):
        raise ToolError(
            "Only main may relay the owner's answers; the owner answers on the console."
        )
    if not quote:
        raise ToolError("user_said must quote what the owner said.")
    if len(quote) > MAX_USER_SAID_CHARS:
        raise ToolError(f"user_said must be a short quote (at most {MAX_USER_SAID_CHARS} chars).")
