"""fall_back: move a manager or helper off its local model, once, onto the next source."""

from typing import TYPE_CHECKING

from claude_sessions.daemon.fallback.prompt import replacement_prompt
from claude_sessions.daemon.fallback.start_again import start_again
from claude_sessions.daemon.helpers import HelperAsk, choose_helper_model, refuse_if_used_up
from claude_sessions.daemon.session import (
    AgentRole,
    ManagedSession,
    SessionError,
    SessionRecord,
    refuse_switching,
    refuse_unlaunchable,
)
from claude_sessions.ipc.ops.agent_pick import Choice, JobKind, choose_model
from claude_sessions.models import (
    ModelRefused,
    Source,
    label,
    launch_model,
    load_role_models,
    parse_ref,
    source_of,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

PRIVATE_WORDS = "A private job never moves off this PC: it waits."
NAMED_WORDS = "It stays on the model its owner picked."
NOT_A_JOB_WORDS = "Only a manager or a helper can be moved off a local model."
NOT_LOCAL_WORDS = "It doesn't run on a local model."
ONCE_WORDS = "It was already moved off a local model once."
MAYBE_SENT_WORDS = "It may already have got its first message. Look at it first."
NOT_STARTED_WORDS = "It hasn't started yet."
NO_PROMPT_WORDS = "Signal doesn't have this job's first message, so it can't start it again."
NO_OTHER_WORDS = "No other source is on, so the job can't move off the local model."
CHANGED_WORDS = "It was stopped or removed meanwhile, so it wasn't moved."


async def fall_back(manager: "SessionManager", agent_id: str, reason: str) -> None:
    """Stop a local agent and start its job once more on another source. Its edits stay.

    Args:
        manager: The daemon's agents.
        agent_id: A manager or helper on a local model; a finished helper is reopened.
        reason: Why, as a phrase: shown as "Moved from <model>: <reason>."

    Raises:
        SessionError: It can't move (in words); it is left as it was.
    """
    session = manager.session(agent_id)
    _refuse(session)
    stops = session.stop_count  # Before any wait: a Stop from here on wins.
    async with manager.helper_lock:  # Picking a model and launching it, as start_helper does.
        _refuse(session)
        manager.falling_back.add(agent_id)  # A switch of models is refused until this ends.
        try:
            await _move(manager, session, reason, stops)
        finally:
            manager.falling_back.discard(agent_id)


async def _move(
    manager: "SessionManager", session: ManagedSession, reason: str, stops: int
) -> None:
    """fall_back's own steps, under its lock."""
    record, agent_id = session.record, session.record.id
    choice = await _replacement(manager, record)
    prompt = await replacement_prompt(record)
    _refuse(session)  # Again: the awaits above let things change.
    if manager.by_id().get(agent_id) is not session or session.stop_count != stops:
        raise SessionError(CHANGED_WORDS)
    old = record.model
    why = f"Moved from {label(parse_ref(old))}: {reason.rstrip('.!? ')}."

    def mark_moved() -> None:
        record.work.moved_from = old
        if record.role is AgentRole.HELPER:  # A finished one is open again.
            record.work.is_open, record.work.outcome = True, None

    await start_again(manager, session, choice.model, why, prompt, mark_moved)


def _refuse(session: ManagedSession) -> None:
    """Everything that rules a move out, the private rule first."""
    record = session.record
    if record.is_private:
        raise SessionError(PRIVATE_WORDS)
    if record.named:
        raise SessionError(NAMED_WORDS)
    if record.role not in (AgentRole.MANAGER, AgentRole.HELPER) or record.room_policy:
        raise SessionError(NOT_A_JOB_WORDS)
    refuse_switching(session)  # The switch under way decides what it runs on.
    if record.work.moved_from is not None:
        raise SessionError(ONCE_WORDS)
    if source_of(record.model) is not Source.LOCAL:
        raise SessionError(NOT_LOCAL_WORDS)
    if record.is_sending_first:  # Only the owner decides whether to send it again.
        raise SessionError(MAYBE_SENT_WORDS)
    if record.work.is_waiting:
        raise SessionError(NOT_STARTED_WORDS)
    if not record.work.prompt:
        raise SessionError(NO_PROMPT_WORDS)


async def _replacement(manager: "SessionManager", record: SessionRecord) -> Choice:
    """The model to move to: the usual pick with local models left out, after the usage guard.

    Raises:
        SessionError: No other source can take the job.
    """
    work = record.work
    if record.role is AgentRole.HELPER:
        parent = manager.by_id().get(record.parent)
        if parent is None:
            raise SessionError("Its manager is gone.")
        # A review's builder_model was kept on the helper, so the reviewer rule still holds.
        builder = next(iter(work.builders), "")
        ask = HelperAsk(work.job, work.prompt, work.size, builder_model=builder)
        choice = await choose_helper_model(manager, parent.record, ask, without_local=True)
        job = work.job
    else:
        job = "orchestration"
        kind = JobKind(job, load_role_models().manager, without_local=True)
        choice = await choose_model(manager, {}, False, kind)
    if source_of(choice.model) is Source.LOCAL:
        raise SessionError(NO_OTHER_WORDS)
    try:
        model = launch_model(choice.model, record.role is AgentRole.MANAGER).model
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    refuse_unlaunchable(manager.adapter, model)
    await refuse_if_used_up(manager, model, choice.verdict, job)
    return Choice(model, choice.why)
