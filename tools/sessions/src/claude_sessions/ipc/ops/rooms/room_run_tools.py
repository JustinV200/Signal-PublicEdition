"""room_run_tools: what a room's members can pick; returns {builtin, servers}."""

from typing import Any

from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """The built-in picks, and this PC's MCP servers less the ones a run never gets."""
    from claude_sessions.agents.claude import room_server_names
    from claude_sessions.roles import ROOM_BUILTIN_PICKS

    return {"builtin": list(ROOM_BUILTIN_PICKS), "servers": room_server_names()}


OP = OpSpec("room_run_tools", (), handle)
