"""throttled_mode: read throttled mode, or change it with `on`, `agents` or both.

The reply is always whether it is on, how many agents may work at once while it is,
how many work now and how many wait for a place. Nothing that runs is stopped
(daemon.throttled_mode).
"""

from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError

# daemon.throttled_mode's MAX_AGENTS: ops don't import the daemon, so a test compares them.
MAX_AGENTS = 100


def check_agents(value: int) -> None:
    """Refuse a number of agents out of range.

    Raises:
        ProtocolError: value isn't 1 to MAX_AGENTS.
    """
    if not 1 <= value <= MAX_AGENTS:
        raise ProtocolError(f"agents must be 1 to {MAX_AGENTS}")


async def handle(ctx: OpContext, args: dict[str, Any]) -> dict[str, Any]:
    """Change what is given; return the view."""
    if args:
        ctx.manager.throttled_mode.set(args.get("on"), args.get("agents"))
        # daemon.throttled_mode's THROTTLED_MODE_EVENT: subscribers read the op again.
        ctx.manager.publish("", None, "throttled_mode", {})
    return ctx.manager.throttled_mode.view()


OP = OpSpec(
    "throttled_mode",
    (
        ArgSpec("on", bool, is_required=False),
        ArgSpec("agents", int, is_required=False, check=check_agents),
    ),
    handle,
)
