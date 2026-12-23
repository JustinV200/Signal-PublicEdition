"""set_full_auto: turn local full auto on or off, or read it (spec 7.4, plan D6 and D10).

With `on`, the switch is set and saved, and applies at once to every session,
running ones included. Without it, nothing changes. Either way the reply is
the current value, which the console shows as the FULL AUTO badge. The
console warns before turning it on; the daemon doesn't ask again.
"""

from typing import Any

from claude_sessions.ipc.ops.approvals import require_approvals
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Set the switch when `on` is given; return its value."""
    full_auto = require_approvals(ctx).full_auto
    if "on" in args:
        full_auto.set(args["on"])
    return {"full_auto": full_auto.is_on}


OP = OpSpec("set_full_auto", (ArgSpec("on", bool, is_required=False),), handle)
