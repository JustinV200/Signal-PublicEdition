"""room_run_result: how a run stands; returns {state, text, error}, plus question while asking."""

from typing import Any

from claude_sessions.ipc.ops.room_args import ROOM
from claude_sessions.ipc.ops.room_run_args import RUN
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """`unknown` for an id never seen or of another room."""
    from claude_sessions.daemon.rooms import room_runs

    return room_runs(ctx.manager).result(args["room"], args["run"])


OP = OpSpec("room_run_result", (RUN, ROOM), handle)
