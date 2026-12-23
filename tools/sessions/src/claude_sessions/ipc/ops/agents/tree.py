"""tree: every agent, main first, then its managers."""

from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the manager's agent tree."""
    return ctx.manager.tree()


OP = OpSpec("tree", (SENDER,), handle)
