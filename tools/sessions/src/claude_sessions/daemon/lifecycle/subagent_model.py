"""Ask an agent to move one of its subagents to another model.

A running subagent can't change model and nothing here sends to it: the parent gets a
fixed sentence and decides. So the reply says it was asked, never that it was done.
"""

from typing import TYPE_CHECKING, Any

from claude_sessions.daemon.lifecycle.switch_options import read_groups, whole_refusal
from claude_sessions.daemon.session import ManagedSession, SessionError
from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.models import ModelRef, Source, label, read_inputs, source_of
from claude_sessions.text import truncate

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

# The only names a subagent call takes.
SUBAGENT_MODELS = ("haiku", "sonnet", "opus", "fable")
WHEN_NOW, WHEN_NEXT = "now", "next"
CANT_MOVE_WORDS = "Its subagents can't be moved from here."
FINISHED_WORDS = "That subagent has finished."
NOT_A_CHOICE_WORDS = "A subagent can only be asked to use haiku, sonnet, opus or fable."
RUNNING = "running"
MAX_NAME_CHARS = 120
ASK_NOW = (
    'The owner wants your subagent "{name}" to run on {label} instead. Stop it and start it '
    'again with model "{model}". Its conversation doesn\'t carry over; its file edits stay.'
)
ASK_NEXT = (
    'The owner wants your subagent "{name}" to use {label} from now on: start the next one '
    'for that job with model "{model}". Leave the running one as it is.'
)


async def ask_subagent_model(
    manager: "SessionManager", agent_id: str, subagent: str, model: str, when: str
) -> dict[str, Any]:
    """Send the parent the request and return {"asked": True}.

    Args:
        manager: The daemon's agents.
        agent_id: The parent.
        subagent: The subagent's id in the tree.
        model: One of SUBAGENT_MODELS.
        when: WHEN_NOW stops the parent's turn so it is read at once; WHEN_NEXT queues it.

    Raises:
        SessionError: The parent or the subagent can't be asked, or the parent's own
            menu refuses the model.
    """
    session = manager.session(agent_id)
    words = whole_refusal(session)
    if words is not None:
        raise SessionError(words)
    if source_of(session.record.model) is not Source.CLAUDE:
        raise SessionError(CANT_MOVE_WORDS)
    name = _running_name(session, subagent)
    if model not in SUBAGENT_MODELS:
        raise SessionError(NOT_A_CHOICE_WORDS)
    words = await _menu_refusal(manager, session, model)
    if words is not None:
        raise SessionError(words)
    sentence = (ASK_NOW if when == WHEN_NOW else ASK_NEXT).format(
        name=name, label=label(ModelRef(Source.CLAUDE, model)), model=model
    )
    await manager.send(agent_id, sentence, interrupt=when == WHEN_NOW)
    manager.note_interaction(agent_id, is_owner_message=True)
    return {"asked": True}


def _running_name(session: ManagedSession, subagent: str) -> str:
    """The running subagent's description as one line.

    Raises:
        SessionError: It has finished, or there is no such one.
    """
    for entry in REGISTRY.nodes(session):
        if entry["id"] == subagent and entry["state"] == RUNNING:
            return truncate(" ".join(str(entry["description"]).split()), MAX_NAME_CHARS)
    raise SessionError(FINISHED_WORDS)


async def _menu_refusal(
    manager: "SessionManager", session: ManagedSession, model: str
) -> str | None:
    """What the parent's own menu says against this Claude model, or None."""
    groups = await read_groups(manager, session, read_inputs())
    claude = next(group for group in groups if group["source"] == Source.CLAUDE.value)
    if claude["refused"] is not None:
        return claude["refused"]
    return next(option["refused"] for option in claude["options"] if option["ref"] == model)
