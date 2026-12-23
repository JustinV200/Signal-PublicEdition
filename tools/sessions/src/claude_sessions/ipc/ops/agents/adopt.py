"""adopt: take over a Claude Code session open in VS Code or a terminal as a manager (spec 7.3).

Give its pid or its Claude session id (list_live shows both). Its folder must
be inside a repo root. The reply is the adopted agent's status; its replies
then stream one block at a time (daemon.adopt).
"""

from typing import Any

from claude_sessions.ipc.ops.args import ID_MAX_CHARS, check_session_id
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin
from claude_sessions.ipc.protocol import MAX_PROMPT_CHARS, ProtocolError


def check_pid(value: int) -> None:
    """Refuse a pid that can't name a process.

    Raises:
        ProtocolError: value isn't positive.
    """
    if value <= 0:
        raise ProtocolError(f"{value} isn't a process id")


PID = ArgSpec("pid", int, is_required=False, check=check_pid)
CLAUDE_SESSION_ID = ArgSpec(
    "claude_session_id", str, is_required=False, max_chars=ID_MAX_CHARS, check=check_session_id
)
# Optional here, unlike send's: without one the session gets daemon.adopt.ADOPTED_NOTICE.
FIRST_PROMPT = ArgSpec("prompt", str, is_required=False, max_chars=MAX_PROMPT_CHARS)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Adopt the session; refused unless exactly one of pid and claude_session_id is set."""
    origin, _ = take_origin(args)
    mark = ctx.manager.incoming_mark(origin)
    return await ctx.manager.adopt(
        args.get(PID.name), args.get(CLAUDE_SESSION_ID.name), args.get(FIRST_PROMPT.name), mark
    )


OP = OpSpec("adopt", (PID, CLAUDE_SESSION_ID, FIRST_PROMPT, *ORIGIN_ARGS), handle)
