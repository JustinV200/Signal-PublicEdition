"""compact: compact an agent's context now, or right after its running turn (spec 7.1, 7.2)."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Compact ahead of any queued prompt; returns the status with the turn_id and queued."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.context import running_keeper

    return await running_keeper().compact(args["id"])


OP = OpSpec("compact", (ID, SENDER), handle)
