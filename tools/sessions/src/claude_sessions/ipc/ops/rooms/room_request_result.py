"""room_request_result: how a room request is going; returns {state, text, error}."""

from typing import Any

from claude_sessions.ipc.ops.room_args import AGENT_ID, ROOM, TURN_ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec

# The request's callers know working, done, failed and unknown.
STATE_NAMES = {"asking": "working", "stopped": "failed"}


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """State (working, done, failed or unknown), the agent's last message and its error."""
    from claude_sessions.daemon.rooms import room_runs

    run = args["agent_id"]
    if args["turn_id"] != run:
        return {"state": "unknown", "text": "", "error": None}
    result = room_runs(ctx.manager).result(args["room"], run)
    state = STATE_NAMES.get(result["state"], result["state"])
    return {"state": state, "text": result["text"], "error": result["error"]}


OP = OpSpec("room_request_result", (ROOM, AGENT_ID, TURN_ID), handle)
