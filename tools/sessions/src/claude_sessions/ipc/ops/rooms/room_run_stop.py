"""room_run_stop: stop a run, or make sure an unstarted id never starts; returns its state."""

from typing import Any

from claude_sessions.ipc.ops.room_args import ROOM
from claude_sessions.ipc.ops.room_run_args import RUN
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """`stopped` only once nothing the run started is alive."""
    from claude_sessions.daemon.rooms import room_runs
    from claude_sessions.daemon.session import SessionError

    try:
        return await room_runs(ctx.manager).stop(args["room"], args["run"])
    except OSError as error:
        raise SessionError("couldn't record the run as stopped; try again") from error


OP = OpSpec("room_run_stop", (RUN, ROOM), handle)
