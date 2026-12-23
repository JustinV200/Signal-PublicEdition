"""subagent_model: ask an agent to move one of its subagents to another model."""

from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.ops.turns.set_model import MODEL
from claude_sessions.ipc.protocol import ProtocolError


def check_when(value: str) -> None:
    """Refuse anything but "now" or "next".

    Raises:
        ProtocolError: See above.
    """
    if value not in ("now", "next"):
        raise ProtocolError('when must be "now" or "next"')


ARGS = (
    session_id_arg("agent"),
    session_id_arg("subagent"),
    MODEL,
    ArgSpec("when", str, max_chars=4, check=check_when),
)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Return {asked: true}; the parent decides what to do."""
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.lifecycle import ask_subagent_model

    return await ask_subagent_model(
        ctx.manager, args["agent"], args["subagent"], args["model"], args["when"]
    )


OP = OpSpec("subagent_model", ARGS, handle)
