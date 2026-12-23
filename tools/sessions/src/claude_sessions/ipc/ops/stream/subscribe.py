"""subscribe: stream every agent's events on this connection (spec 7.16, plan D1 and D8).

The reply acknowledges the client kind; then the daemon writes the snapshot
lines and live events, one JSON object per line, until the client hangs up
(see daemon.events.feed_subscription). The handler returns the manager's
Subscription, which tells the server to keep streaming.
"""

from typing import Any

from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError

# Who is subscribing (plan D8); approval routing tells them apart later.
CLIENT_KINDS = frozenset({"console", "voice", "rcs", "other"})
MAX_CLIENT_CHARS = 16


def check_client(value: str) -> None:
    """Refuse a client kind that isn't one of CLIENT_KINDS.

    Raises:
        ProtocolError: value isn't a known kind.
    """
    if value not in CLIENT_KINDS:
        raise ProtocolError(f'"client" must be one of {", ".join(sorted(CLIENT_KINDS))}')


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return a new Subscription for the server to stream."""
    return ctx.manager.subscribe(args["client"])


OP = OpSpec(
    "subscribe", (ArgSpec("client", str, max_chars=MAX_CLIENT_CHARS, check=check_client),), handle
)
