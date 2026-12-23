"""move_off_local: a local agent's work isn't good enough, so its job starts once more
elsewhere (daemon.fallback)."""

from typing import Any

from claude_sessions.ipc.ops.agent_pick import MAX_WHY_CHARS, clean_why
from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER

REASON = ArgSpec("reason", str, max_chars=MAX_WHY_CHARS)
NOT_YOURS_WORDS = "You can only move an agent you started."


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return the agent's status on its new model. No sender is the owner's console."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.fallback import fall_back
    from claude_sessions.daemon.session import AgentRole, SessionError, session_status

    agents = ctx.manager.by_id()
    sender, target = args.get(SENDER.name), ctx.manager.session(args["id"])
    if sender is not None and target.record.parent != sender:
        caller = agents.get(sender)
        if caller is None or caller.record.role is not AgentRole.MAIN:
            raise SessionError(NOT_YOURS_WORDS)
    reason = clean_why(args["reason"])
    if not reason:
        raise SessionError("Say what isn't good enough (reason).")
    await fall_back(ctx.manager, args["id"], reason)
    return session_status(target, 0)


OP = OpSpec("move_off_local", (ID, REASON, SENDER), handle)
