"""private_start: the owner's private job, from the console's "New manager" form.

No MCP tool or CLI command sends it, and a request that names a sender is refused. It asks
no window: only the owner reaches it, and it only takes tools away.
"""

from typing import Any

from claude_sessions.ipc.ops.agent_args import MODEL, NAME, path_arg
from claude_sessions.ipc.ops.args import PROMPT
from claude_sessions.ipc.ops.owner.owner_start import REQUEST
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.text_origin import SENDER
from claude_sessions.ipc.protocol import ProtocolError

_OWNER_ONLY = "Only the owner can start a private job, from the console."


def check_allow(value: list) -> None:
    """Refuse anything but a list of the tools a private job may be allowed.

    Raises:
        ProtocolError: value holds something else.
    """
    # The names are session.private.job.ALLOWABLE; op specs load without the daemon.
    if not all(item in ("shell", "web", "mail") for item in value):
        raise ProtocolError("allow may only hold shell, web and mail")


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Start it, or leave it waiting; a repeated request returns the same job."""
    from claude_sessions.daemon.private.start import PrivateAsk, start_private
    from claude_sessions.daemon.session import SessionError

    if args.get(SENDER.name) is not None:
        raise SessionError(_OWNER_ONLY)
    ask = PrivateAsk(
        args["request"],
        args["repo"],
        args["prompt"],
        args.get("model") or "",
        args.get("name") or "",
        tuple(dict.fromkeys(args.get("allow") or ())),
    )
    return await start_private(ctx.manager, ask)


OP = OpSpec(
    "private_start",
    (
        REQUEST,
        path_arg("repo"),
        PROMPT,
        NAME,
        MODEL,
        ArgSpec("allow", list, is_required=False, check=check_allow),
        SENDER,
    ),
    handle,
)
