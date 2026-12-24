"""clear: clear an agent through a handoff doc; it keeps its id and place in the tree (7.1, 7.2)."""

from typing import Any

from claude_sessions.ipc.ops.args import ID
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER

_NAMED_WORDS = "The owner set this manager up, so only they can clear it."


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Start the handoff and clear in the background; returns the status and the doc's path."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.context import running_keeper
    from claude_sessions.daemon.session import SessionError

    if args.get(SENDER.name) is not None and ctx.manager.session(args["id"]).record.named:
        raise SessionError(_NAMED_WORDS)
    return running_keeper().clear(args["id"])


OP = OpSpec("clear", (ID, SENDER), handle)
