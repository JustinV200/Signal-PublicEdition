"""open_named: the agent of the manager the owner set up by this name, made when it has none.

It starts no process. No MCP tool or CLI command sends it.
"""

from typing import Any

from claude_sessions.ipc.ops.named_args import NAME, owner_reply
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {agent, name, state, model_label, is_local}, or a refusal with its code."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.named import open_named
    from claude_sessions.daemon.room_text import TextOrigin

    async def work() -> dict[str, Any]:
        mark = ctx.manager.incoming_mark(TextOrigin(), is_new=True)
        return open_named(ctx.manager, args["name"], mark)

    return await owner_reply(args, "open", work)


OP = OpSpec("open_named", (NAME, SENDER), handle)
