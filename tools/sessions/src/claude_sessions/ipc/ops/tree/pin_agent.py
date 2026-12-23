"""pin_agent: pin an agent to the top group of Home's tree, or unpin it (main can't be pinned)."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Pin or unpin; returns {id, pinned}."""
    return ctx.manager.set_pinned(args["id"], args["pinned"])


OP = OpSpec("pin_agent", (ID, ArgSpec("pinned", bool)), handle)
