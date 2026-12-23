"""The "Checking the model file" line an abliterated agent shows while it starts.

Its start awaits the file check (models.pins), which can take minutes. ManagedSession sets
the line and the reader takes it off again, so the agent's own task line comes back.
"""

from claude_sessions.agents import AgentSession
from claude_sessions.daemon.session.record import SessionRecord
from claude_sessions.models import ModelRefused, Source, load_choices, parse_ref, source_of
from claude_sessions.models.abliterated import is_abliterated

CHECKING_TASK = "Checking the model file"


def task_while_starting(record: SessionRecord, model: str | None) -> str | None:
    """Put the line on the record when `model` is abliterated.

    Returns:
        The task line it replaced, to give back to start_checked.
    """
    before = record.current_task
    if source_of(model) is Source.LOCAL and _is_cut(model):
        record.current_task = CHECKING_TASK
    return None if before == CHECKING_TASK else before


def _is_cut(model: str | None) -> bool:
    try:
        return is_abliterated(parse_ref(model), load_choices().abliterated.marked)
    except ModelRefused:
        return False


async def start_checked(
    agent: AgentSession, record: SessionRecord, task_before: str | None, publish
) -> None:
    """agent.start(), then the line off again, however the start ended.

    Raises:
        Whatever start() raises.
    """
    try:
        await agent.start()
    finally:
        if record.current_task == CHECKING_TASK:
            record.current_task = task_before
            publish()
