"""set_model: switch a live agent's model; the session moves to it and the record keeps it (D7).

A stopped agent is refused (resume it first): only the live agent can check the name.
"""

from typing import Any

from claude_sessions.ipc.ops.args import session_id_arg
from claude_sessions.ipc.ops.spec import ArgSpec, OpContext, OpSpec
from claude_sessions.ipc.protocol import ProtocolError
from claude_sessions.models import MAX_MODEL_CHARS, cap_for_launch

AGENT = session_id_arg("agent")


def check_model(value: str) -> None:
    """Refuse a blank model name (an alias like "sonnet" or a full id is fine).

    Raises:
        ProtocolError: value is empty or only spaces.
    """
    if not value.strip():
        raise ProtocolError("model can't be blank")


MODEL = ArgSpec("model", str, max_chars=MAX_MODEL_CHARS, check=check_model)


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """Switch the model and return the agent's status (its tree node shows the model).

    A model above the ceiling switches to the ceiling model instead, and the status says so
    in `model_capped`.
    """
    # Imported here: clients load op specs without the daemon's code.
    from claude_sessions.daemon.session import one_at_a_time

    asked = args["model"].strip()
    capped = cap_for_launch(asked)
    session = ctx.manager.session(args["agent"])
    async with one_at_a_time(session):
        await session.set_model(capped.model if capped.words else asked)
    status = ctx.manager.status(args["agent"], 0)
    if capped.words:
        status["model_capped"] = capped.words
    return status


OP = OpSpec("set_model", (AGENT, MODEL), handle)
