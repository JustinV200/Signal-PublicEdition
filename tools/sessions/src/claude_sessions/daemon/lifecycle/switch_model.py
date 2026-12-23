"""Switch a running agent's model, as the model menu's press asks: live within its source,
and by switch.py to another one, or to or from an abliterated model."""

from typing import TYPE_CHECKING, Any

from claude_sessions.daemon.lifecycle.switch import start_switch
from claude_sessions.daemon.lifecycle.switch_checks import model_refusal
from claude_sessions.daemon.lifecycle.switch_options import whole_refusal
from claude_sessions.daemon.session import PICKED_WORDS, SessionError
from claude_sessions.models import ModelRefused, label, parse_ref, read_inputs, source_of
from claude_sessions.models.abliterated import needs_restart

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager


async def switch_model(manager: "SessionManager", agent_id: str, model: str) -> dict[str, Any]:
    """Switch the agent to `model` and return {"state": "switched", "label"}; to another
    source, or to or from an abliterated model, start the move and return
    {"state": "started", "label"}.

    Never switches to anything but `model`: one the ceiling would lower is refused.

    Raises:
        SessionError: With the plain reason; the agent keeps its model. The panel puts
            "Couldn't switch:" in front, so no reason starts with it.
    """
    session = manager.session(agent_id)
    words = whole_refusal(session)
    if words is not None:
        raise SessionError(words)
    try:
        ref = parse_ref(model)
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    current = session.record.model
    inputs = read_inputs()
    marked = inputs.choices.abliterated.marked
    # Its tools are set when it starts, so this move restarts it, as one to another source does.
    is_restart = needs_restart(current, ref, marked)
    if ref.source is not source_of(current) or (is_restart and ref.stored != current):
        return await start_switch(manager, agent_id, model)
    words = model_refusal(ref, session.record.role.value, inputs, session.record.is_private)
    if words is not None:
        raise SessionError(words)
    if is_restart:  # The abliterated model it already runs on: nothing to change.
        return {"state": "switched", "label": label(ref, marked)}
    try:
        await session.set_model(model, why=PICKED_WORDS)
    except SessionError as error:
        # set_model's own sentence starts "Couldn't switch"; the agent's words are enough.
        raise SessionError(str(error.__cause__ or error)) from error
    return {"state": "switched", "label": label(ref, marked)}
