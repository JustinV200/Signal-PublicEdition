"""subagent_transcript: a page of one subagent's full log, for Home's transcript view (read only).

It never writes or sends anything; the log is Claude Code's own file.
"""

import asyncio
from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec

SUB_MAX_CHARS = 64


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """The page, or {"found": False} when the subagent's log isn't on disk.

    Raises:
        SessionError: No such agent, or the offsets are wrong (replaced log, both, negative).
    """
    # Imported here: clients load op specs without the daemon's code or the SDK.
    from claude_sessions.daemon.session import SessionError
    from claude_sessions.repos import find_subagent_log, read_page

    claude_id = ctx.manager.session(args["id"]).record.claude_session_id
    log = await asyncio.to_thread(find_subagent_log, claude_id, args["sub"])
    if log is None:
        return {"found": False}
    try:
        return await asyncio.to_thread(
            lambda: read_page(log, after=args.get("after"), before=args.get("before"))
        )
    except ValueError as error:
        raise SessionError(str(error)) from error


OP = OpSpec(
    "subagent_transcript",
    (
        ID,
        ArgSpec("sub", str, max_chars=SUB_MAX_CHARS),
        ArgSpec("after", int, is_required=False),
        ArgSpec("before", int, is_required=False),
    ),
    handle,
)
