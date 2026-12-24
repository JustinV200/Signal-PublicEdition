"""switch_named: switch a named manager's model, with its chat or into a new one."""

from typing import Any

from claude_sessions.ipc.ops.named_args import NAME, owner_reply
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.ops.turns.set_model import MODEL

NEW_CHAT = ArgSpec("new_chat", bool, is_required=False)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {state: "switched" | "started", label, is_local}, or a refusal with its code."""
    # Imported here: op specs load in the client too, which never imports the daemon.
    from claude_sessions.daemon.named import switch_named

    model, is_new_chat = args["model"].strip(), args.get(NEW_CHAT.name, False)
    return await owner_reply(
        args, "switch", lambda: switch_named(ctx.manager, args["name"], model, is_new_chat)
    )


OP = OpSpec("switch_named", (NAME, MODEL, NEW_CHAT, SENDER), handle)
