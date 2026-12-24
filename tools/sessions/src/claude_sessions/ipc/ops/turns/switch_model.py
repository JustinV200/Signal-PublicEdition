"""switch_model: the model menu's press. set_model is the plain op; this one never lowers."""

from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.turns.set_model import MODEL


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {state: "switched", label}, or refuse in words."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.lifecycle import switch_model
    from claude_sessions.daemon.session import one_at_a_time

    async with one_at_a_time(ctx.manager.session(args["agent"])):
        return await switch_model(ctx.manager, args["agent"], args["model"].strip())


OP = OpSpec("switch_model", (session_id_arg("agent"), MODEL), handle)
