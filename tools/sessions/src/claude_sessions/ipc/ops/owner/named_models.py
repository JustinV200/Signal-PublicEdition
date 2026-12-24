"""named_models: what a named manager could switch to, also while it isn't running."""

from typing import Any

from claude_sessions.ipc.ops.named_args import NAME, owner_reply
from claude_sessions.ipc.ops.spec import OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {usage, refused, groups} (see daemon.named.models), or a refusal with its code."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.named import named_models

    return await owner_reply(args, "switch", lambda: named_models(ctx.manager, args["name"]))


OP = OpSpec("named_models", (NAME, SENDER), handle)
