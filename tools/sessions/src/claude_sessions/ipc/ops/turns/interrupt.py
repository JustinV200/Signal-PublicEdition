"""interrupt: stop an agent's running turn; it stays live and moves on to its queue."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Interrupt the turn (a no-op when idle) and return the status."""
    return await ctx.manager.interrupt(args["id"])


OP = OpSpec("interrupt", (ID,), handle)
