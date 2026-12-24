"""stop_named: stop a named manager's running turn; nothing when none runs."""

from typing import Any

from claude_sessions.ipc.ops.named_args import NAME, owner_reply
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Interrupt the turn as `interrupt` does; return {}, or a refusal with its code."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.named import find_opened

    async def work() -> dict[str, Any]:
        # Through the manager, so it also wins over a message that is waking it.
        await ctx.manager.interrupt(find_opened(ctx.manager, args["name"]).record.id)
        return {}

    return await owner_reply(args, "stop", work)


OP = OpSpec("stop_named", (NAME, SENDER), handle)
