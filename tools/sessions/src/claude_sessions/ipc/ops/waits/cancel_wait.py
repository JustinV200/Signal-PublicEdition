"""cancel_wait: end an open wait and delete its scheduler item.

The console's Cancel and main may end any wait; the sessions MCP server passes `agent`
(the caller's own id) for a manager, so it can cancel only its own.
"""

import re
from dataclasses import replace
from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import ProtocolError

# daemon.waits' ids: "w-" and 8 hex digits.
WAIT_ID_PATTERN = re.compile(r"w-[0-9a-f]{8}")
WAIT_ID_MAX_CHARS = 10


def _check_wait_id(value: str) -> None:
    if not WAIT_ID_PATTERN.fullmatch(value):
        raise ProtocolError(f"{value!r} isn't a wait id")


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Cancel the wait; returns its view."""
    return await ctx.manager.waits.cancel(args["id"], args.get("agent"))


OP = OpSpec(
    "cancel_wait",
    (
        ArgSpec("id", str, max_chars=WAIT_ID_MAX_CHARS, check=_check_wait_id),
        replace(session_id_arg("agent"), is_required=False),
        SENDER,
    ),
    handle,
)
