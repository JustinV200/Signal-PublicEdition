"""add_wait: an agent waits on something; the scheduler fires it as a message to that agent.

`agent` is the waiting agent: the sessions MCP server fills it from the agent's own
SIGNAL_AGENT_ID, never from the model. Exactly one of `in_minutes` (check back once after
that long) or `trigger` (a scheduler trigger object, time or event) is given. Refused in
words while the scheduler is off or not set up (daemon.waits).
"""

from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError

# Room for "the PR #123 in Signal merges or its CI fails"; also the message's text.
MAX_WHAT_CHARS = 300
MAX_IN_MINUTES = 30 * 24 * 60


def _check_what(value: str) -> None:
    if not value.strip():
        raise ProtocolError("what must say what the wait is for")


def _check_in_minutes(value: int) -> None:
    if not 1 <= value <= MAX_IN_MINUTES:
        raise ProtocolError(f"in_minutes must be 1 to {MAX_IN_MINUTES}")


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Make the wait for an existing agent; returns its view."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.waits import WaitRequest

    ctx.manager.status(args["agent"], 0)  # Refuses an unknown agent.
    request = WaitRequest(
        args["agent"], args["what"].strip(), args.get("in_minutes"), args.get("trigger")
    )
    return await ctx.manager.waits.add(request)


OP = OpSpec(
    "add_wait",
    (
        session_id_arg("agent"),
        ArgSpec("what", str, max_chars=MAX_WHAT_CHARS, check=_check_what),
        ArgSpec("in_minutes", int, is_required=False, check=_check_in_minutes),
        ArgSpec("trigger", dict, is_required=False),
    ),
    handle,
)
