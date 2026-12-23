"""switch_options: what the model menu offers one agent, and why a choice is off."""

from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {usage, refused, groups} (see daemon.lifecycle.switch_options)."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.lifecycle import switch_options

    return await switch_options(ctx.manager, args["agent"])


OP = OpSpec("switch_options", (session_id_arg("agent"),), handle)
