"""restart: start a dead agent again under the same id, from its handoff or transcript (7.1, 7.2).

The console's Restart button on an agent in `error`. Restarting main also
resets its keeper's count, as ensure_main does.
"""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec

MAIN_ROLE = "main"


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Restart the agent; returns its status (state "working")."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.lifecycle import reset_main_restarts, restart_agent
    from claude_sessions.daemon.session import one_at_a_time, refuse_stopped

    if ctx.manager.status(args["id"], 0)["role"] == MAIN_ROLE:
        reset_main_restarts()
    session = ctx.manager.session(args["id"])
    presses = session.stop_presses
    async with one_at_a_time(session):
        refuse_stopped(session, presses)  # Stop was pressed while this waited its turn.
        return await restart_agent(ctx.manager, args["id"])


OP = OpSpec("restart", (ID,), handle)
