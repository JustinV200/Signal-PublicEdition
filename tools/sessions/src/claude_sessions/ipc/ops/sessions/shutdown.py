"""shutdown: asks the daemon to stop every session and exit."""

from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, bool]:
    """Signal shutdown; the daemon exits after this reply is sent."""
    ctx.on_shutdown()
    return {"stopping": True}


OP = OpSpec("shutdown", (), handle)
