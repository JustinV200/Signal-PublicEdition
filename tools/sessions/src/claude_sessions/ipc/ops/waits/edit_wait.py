"""edit_wait: change an open wait's words and/or when it fires.

The console's Edit and main may change any wait; `agent` (the caller's own id) limits it to
that agent's own, as in cancel_wait. Give at least one of `what`, `in_minutes` (check once
after that long from now) or `trigger` (a scheduler trigger object), and not both of the
last two. The scheduler item is rewritten as the wait's own agent (daemon.waits).
"""

from dataclasses import replace
from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.waits.add_wait import MAX_WHAT_CHARS, _check_in_minutes, _check_what
from claude_sessions.ipc.ops.waits.cancel_wait import WAIT_ID_MAX_CHARS, _check_wait_id


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Edit the wait; returns its new view."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.waits import WaitChange

    what = args.get("what")
    change = WaitChange(
        what.strip() if what is not None else None, args.get("in_minutes"), args.get("trigger")
    )
    return await ctx.manager.waits.edit(args["id"], change, args.get("agent"))


OP = OpSpec(
    "edit_wait",
    (
        ArgSpec("id", str, max_chars=WAIT_ID_MAX_CHARS, check=_check_wait_id),
        ArgSpec("what", str, is_required=False, max_chars=MAX_WHAT_CHARS, check=_check_what),
        ArgSpec("in_minutes", int, is_required=False, check=_check_in_minutes),
        ArgSpec("trigger", dict, is_required=False),
        replace(session_id_arg("agent"), is_required=False),
    ),
    handle,
)
