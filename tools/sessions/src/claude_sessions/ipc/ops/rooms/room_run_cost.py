"""room_run_cost: what a room's runs cost on this PC; returns {own_usd, others_usd, runs}."""

from typing import Any

from claude_sessions.ipc.ops.room_args import ROOM
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """This PC's totals only."""
    from claude_sessions.config import load_settings
    from claude_sessions.daemon.rooms import read_costs

    return read_costs(load_settings().state_dir, args["room"])


OP = OpSpec("room_run_cost", (ROOM,), handle)
