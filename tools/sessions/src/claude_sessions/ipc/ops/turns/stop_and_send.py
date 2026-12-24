"""stop_and_send: interrupt a busy agent's turn and deliver the prompt next (Stop & send, 7.2)."""

from typing import Any

from claude_sessions.ipc.ops.args import ID, PROMPT
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Interrupt and send ahead of the queue (plain send when idle); returns turn_id and queued."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.named import refuse_command
    from claude_sessions.daemon.room_text import refuse_to_main
    from claude_sessions.daemon.session.reader import WAIT_MARKER

    origin, _ = take_origin(args)
    sessions = ctx.manager.by_id()
    refuse_to_main(sessions, origin.sender, args["id"])
    refuse_command(sessions, origin.sender, args["id"], args["prompt"])
    ctx.manager.set_room_mark(args["id"], ctx.manager.incoming_mark(origin))
    status = await ctx.manager.send(args["id"], args["prompt"], interrupt=True)
    # Only ops stamp an interaction, so the agent's own turns and daemon-internal sends
    # (waits firing, handoffs, relays) never count.
    is_owners = origin.sender is None and not args["prompt"].startswith(WAIT_MARKER)
    ctx.manager.note_interaction(args["id"], is_owner_message=is_owners)
    return status


OP = OpSpec("stop_and_send", (ID, PROMPT, *ORIGIN_ARGS), handle)
