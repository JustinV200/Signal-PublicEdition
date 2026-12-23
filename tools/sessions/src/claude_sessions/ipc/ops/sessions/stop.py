"""stop: end a managed session's CLI process."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Stop the session."""
    return await ctx.manager.stop(args["id"])


OP = OpSpec("stop", (ID, SENDER), handle)
