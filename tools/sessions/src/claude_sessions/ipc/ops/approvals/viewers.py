"""viewers: the console reports whether a desktop or phone page is open (plan D8).

Sent on every change and as a heartbeat every 30 s. A "present" report stays
fresh for 90 s; while it does, approvals go to the console cards, otherwise to
the desktop dialog.
"""

from typing import Any

from claude_sessions.ipc.ops.approvals import require_approvals
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Record the report; return whether approvals now go to the console."""
    presence = require_approvals(ctx).presence
    presence.report(args["present"])
    return {"present": presence.is_fresh}


OP = OpSpec("viewers", (ArgSpec("present", bool),), handle)
