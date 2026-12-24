"""send: a prompt to a live agent; it queues while the agent is busy (spec 7.2)."""

from typing import Any

from claude_sessions.ipc.ops.args import ID, PROMPT
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import ORIGIN_ARGS, take_origin


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Send now when idle, else queue; returns the status with turn_id and queued."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.named import refuse_command
    from claude_sessions.daemon.room_text import refuse_to_main
    from claude_sessions.daemon.session.reader import WAIT_MARKER

    origin, _ = take_origin(args)
    sessions = ctx.manager.by_id()
    refuse_to_main(sessions, origin.sender, args["id"])
    refuse_command(sessions, origin.sender, args["id"], args["prompt"])
    # Before the send: a send that then fails leaves a mark, never the reverse.
    ctx.manager.set_room_mark(args["id"], ctx.manager.incoming_mark(origin))
    status = await ctx.manager.send(args["id"], args["prompt"])
    # Only ops stamp an interaction, so the agent's own turns and daemon-internal sends
    # (waits firing, handoffs, relays) never count.
    # The scheduler's message_agent action sends a fired wait through this op, marker first
    # (tools/scheduler actions/message_agent.py): the agent's own wait, not the owner.
    if not args["prompt"].startswith(WAIT_MARKER):
        ctx.manager.note_interaction(args["id"], is_owner_message=origin.sender is None)
    return status


OP = OpSpec("send", (ID, PROMPT, *ORIGIN_ARGS), handle)
