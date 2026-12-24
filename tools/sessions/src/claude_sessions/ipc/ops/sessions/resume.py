"""resume: continue a past Claude Code session (by its session UUID) as a managed one."""

from typing import Any

from claude_sessions.ipc.ops.args import PROMPT, session_id_arg
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Resume the session with a new prompt."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.named import refuse_command
    from claude_sessions.daemon.room_text import refuse_to_main
    from claude_sessions.daemon.session.reader import WAIT_MARKER

    origin, _ = take_origin(args)
    sessions = ctx.manager.by_id()
    refuse_to_main(sessions, origin.sender, args["session"])
    refuse_command(sessions, origin.sender, args["session"], args["prompt"])
    mark = ctx.manager.incoming_mark(origin)
    status = await ctx.manager.resume(args["session"], args["prompt"], mark)
    # Only ops stamp an interaction, so the agent's own turns and daemon-internal sends
    # (waits firing, handoffs, relays) never count.
    is_owners = origin.sender is None and not args["prompt"].startswith(WAIT_MARKER)
    ctx.manager.note_interaction(status["id"], is_owner_message=is_owners)
    return status


OP = OpSpec("resume", (session_id_arg("session"), PROMPT, *ORIGIN_ARGS), handle)
