"""owner_start_result: how an owner_start request stands (asking, started, denied, failed or
unknown). Unknown is only ever an ordinary reply: a daemon that can't answer gives an error."""

from typing import Any

from claude_sessions.ipc.ops.owner.owner_start import REQUEST
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the request's state."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.owner_start import unknown_reply
    from claude_sessions.daemon.session import SessionError

    starts = ctx.manager.owner_starts
    if starts is None:
        raise SessionError("owner starts aren't wired into this daemon")
    records = [session.record for session in ctx.manager.all_sessions()]
    return starts.find(args["request"], records) or unknown_reply(args["request"])


OP = OpSpec("owner_start_result", (REQUEST,), handle)
