"""Switching a named manager's model, also while it is stopped, and starting its chat anew.

A running one takes the ordinary switch (daemon.lifecycle). Neither path here starts a
process: the next message does.
"""

import asyncio
import uuid
from typing import TYPE_CHECKING, Any

from claude_sessions.daemon.context import forget_band, is_clearing
from claude_sessions.daemon.lifecycle import switch_model
from claude_sessions.daemon.lifecycle.switch_checks import (
    CLEARING_WORDS,
    MOVING_OFF_WORDS,
    look_for,
    model_refusal,
    read_claude_usage,
    unusable_source,
    used_up_refusal,
)
from claude_sessions.daemon.named.old_chat import end_old_chat
from claude_sessions.daemon.named.open import NamedRefused, find_opened
from claude_sessions.daemon.named.wake import is_down, settled
from claude_sessions.daemon.session import (
    PICKED_WORDS,
    SWITCHING_WORDS,
    ManagedSession,
    SessionError,
    SessionState,
    Work,
    one_at_a_time,
    settings_refusal,
)
from claude_sessions.models import (
    ModelRef,
    ModelRefused,
    Source,
    label,
    parse_ref,
    read_inputs,
    source_of,
)
from claude_sessions.models.abliterated import needs_restart

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

NEEDS_NEW_CHAT = "needs_new_chat"
NEEDS_NEW_CHAT_WORDS = (
    "It isn't running, so its model can't write notes for {}. Start a new chat to switch."
)
CHANGED_WORDS = "It was stopped or closed meanwhile, so nothing was switched. Try again."


async def switch_named(
    manager: "SessionManager", name: str, model: str, new_chat: bool = False
) -> dict[str, Any]:
    """Switch the manager the owner calls `name` to `model`.

    Args:
        manager: The daemon's agents.
        name: The name in the owner's settings.
        model: An option's ref.
        new_chat: Stop it and forget its conversation too, whatever it is doing.

    Returns:
        {"state": "switched" or "started", "label", "is_local"}.

    Raises:
        NamedRefused: See find_opened; or it isn't running and only a new chat can switch it.
        SessionError: With the plain reason; it keeps its model and conversation.
    """
    session = find_opened(manager, name)
    try:
        target = parse_ref(model)
    except ModelRefused as error:
        raise SessionError(str(error)) from error
    async with one_at_a_time(session):
        await settled(session)
        agent_id = manager.session(session.record.id).record.id  # Refuses one removed meanwhile.
        if new_chat:
            await _start_new_chat(manager, session, target)
        elif is_down(session):
            _switch_stopped(session, target)
        else:
            done = await switch_model(manager, agent_id, model)
            return {**done, "is_local": target.source is Source.LOCAL}
    return _switched(target)


def _switched(target: ModelRef) -> dict[str, Any]:
    marked = read_inputs().choices.abliterated.marked
    is_local = target.source is Source.LOCAL
    return {"state": "switched", "label": label(target, marked), "is_local": is_local}


def _switch_stopped(session: ManagedSession, target: ModelRef) -> None:
    """Set the model its next message resumes the conversation on. No await in here."""
    record, inputs = session.record, read_inputs()
    marked = inputs.choices.abliterated.marked
    is_other = target.source is not source_of(record.model)
    if target.stored != record.model and (is_other or needs_restart(record.model, target, marked)):
        words = NEEDS_NEW_CHAT_WORDS.format(label(target, marked))
        raise NamedRefused(NEEDS_NEW_CHAT, words)
    words = model_refusal(target, record.role.value, inputs)
    if words is not None:
        raise SessionError(words)
    _set_model(session, target)
    session.set_state(record.state)  # Stamps, saves and publishes.


async def _start_new_chat(
    manager: "SessionManager", session: ManagedSession, target: ModelRef
) -> None:
    """Stop it and give it `target` and an empty conversation. Every check comes first."""
    _refuse_busy(manager, session)
    inputs = read_inputs()
    usage, (gone, _) = await asyncio.gather(
        read_claude_usage(manager, inputs), look_for(inputs, target)
    )
    # No await from here to the stop.
    _refuse_busy(manager, session)
    inputs, record = read_inputs(), session.record
    # As the ordinary switch: only a move to Claude from another source asks what Claude has
    # left. One away from Claude needs no notes here, so nothing of Claude's.
    is_to_claude = target.source is Source.CLAUDE and source_of(record.model) is not Source.CLAUDE
    words = (
        unusable_source(manager, target.source, inputs)
        or (used_up_refusal(session, target.source, usage, inputs) if is_to_claude else None)
        or model_refusal(target, record.role.value, inputs)
        or gone
        or settings_refusal(session, target.stored)
    )
    if words is not None:
        raise SessionError(words)
    stops = session.stop_count
    await session.stop()
    is_ours = manager.by_id().get(record.id) is session and session.stop_count == stops + 1
    if not is_ours:  # Someone else's Stop or Close wins.
        raise SessionError(CHANGED_WORDS)
    await end_old_chat(manager, session)
    if manager.by_id().get(record.id) is not session:
        raise SessionError(CHANGED_WORDS)
    # No await from here: end_old_chat left nothing behind.
    _set_model(session, target)
    _forget_chat(session)
    session.set_state(SessionState.STOPPED)


def _refuse_busy(manager: "SessionManager", session: ManagedSession) -> None:
    """Refuse while something else is replacing its conversation or its process."""
    agent_id = session.record.id
    if manager.by_id().get(agent_id) is not session:
        raise SessionError(CHANGED_WORDS)
    if session.hold is not None:
        raise SessionError(SWITCHING_WORDS)
    if is_clearing(agent_id):
        raise SessionError(CLEARING_WORDS)
    if agent_id in manager.falling_back:
        raise SessionError(MOVING_OFF_WORDS)


def _set_model(session: ManagedSession, target: ModelRef) -> None:
    session.record.model, session.record.model_why = target.stored, PICKED_WORDS
    session.switch_note = None  # "It keeps <the old model>" is no longer true.


def _forget_chat(session: ManagedSession) -> None:
    """Nothing of the old conversation may count for, or reach, the new one."""
    session.chat_count += 1
    record = session.record
    record.claude_session_id = str(uuid.uuid4())
    # No total: the conversation hasn't begun (wake.is_unsaved).
    record.ctx_pct, record.compaction_count, record.cli_total_usd = None, 0, None
    record.last_handoff, record.current_task, record.last_texts = None, None, []
    record.progress_pct, record.next_step = None, None
    record.first_prompts, record.is_sending_first = [], False
    record.work, record.error = Work(), None
    forget_band(record.id)
