"""note_interaction: record that the owner opened an agent's view, so Home sorts it up.

With is_answered (the "Done" button) it also clears the agent's needs_owner flag.
It works on a stopped manager and starts no turn.
"""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER

IS_ANSWERED = ArgSpec("is_answered", bool, is_required=False)
# The flag's time as the card was drawn with, so Done on an old page clears nothing newer.
NEEDS_OWNER_AT = ArgSpec("needs_owner_at", str, is_required=False, max_chars=64)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Stamp the agent's last interaction (main is accepted; it isn't sorted)."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.session import SessionError
    from claude_sessions.text import format_local_time

    agent_id, is_answered = args["id"], args.get(IS_ANSWERED.name, False)
    if is_answered:
        if args.get(SENDER.name) is not None:
            raise SessionError("Only the owner can mark this as answered.")
        raised_at = ctx.manager.session(agent_id).record.needs_owner_at
        drawn = args.get(NEEDS_OWNER_AT.name)
        # No await between this compare and the clear.
        if None not in (drawn, raised_at) and format_local_time(raised_at) != drawn:
            return {"id": agent_id, "noted": False}
    ctx.manager.note_interaction(agent_id, is_owner_message=is_answered)
    return {"id": agent_id, "noted": True}


OP = OpSpec("note_interaction", (ID, IS_ANSWERED, NEEDS_OWNER_AT, SENDER), handle)
