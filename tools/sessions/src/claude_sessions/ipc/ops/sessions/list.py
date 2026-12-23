"""list: every managed session the daemon knows, live or not."""

from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the manager's session list."""
    return ctx.manager.list()


OP = OpSpec("list", (SENDER,), handle)
