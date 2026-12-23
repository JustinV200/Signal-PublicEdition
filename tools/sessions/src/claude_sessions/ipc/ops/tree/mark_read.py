"""mark_read: mark one agent's (or every agent's) chat messages as seen; sends nothing to agents."""

from typing import Any

from claude_sessions.ipc.ops.args import ID_MAX_CHARS, check_session_id
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Zero the unread count of one agent, or of all when no id is given; returns {read: [ids]}."""
    return ctx.manager.mark_read(args.get("id"))


OP = OpSpec(
    "mark_read",
    (ArgSpec("id", str, is_required=False, max_chars=ID_MAX_CHARS, check=check_session_id),),
    handle,
)
