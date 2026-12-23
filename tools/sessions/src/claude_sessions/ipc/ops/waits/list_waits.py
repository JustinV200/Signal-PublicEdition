"""list_waits: every open wait (only one agent's when `agent` is given), oldest first.

The Scheduler page reads its agent-wait rows from here (u11).
"""

from dataclasses import replace
from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """The open waits as {"waits": [{id, agent, what, since, next_check, item_id}]}."""
    return {"waits": ctx.manager.waits.views(args.get("agent"))}


OP = OpSpec("list_waits", (replace(session_id_arg("agent"), is_required=False),), handle)
