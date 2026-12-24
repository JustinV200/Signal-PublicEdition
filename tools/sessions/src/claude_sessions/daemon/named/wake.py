"""Starting a named manager's process with the message that came for it.

A message to an ordinary stopped agent is refused; one to a named manager starts it again on
its own conversation. SessionManager calls this from inside the agent's lock
(session.one_at_a_time), so a second message waits and then finds it running.
"""

import asyncio
import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.context import cleared_prompt
from claude_sessions.daemon.session import (
    STOPPED_WORDS,
    ManagedSession,
    SessionError,
    SessionRecord,
    refuse_stopped,
    resumed_status,
)
from claude_sessions.models import Source, source_of
from claude_sessions.repos import has_transcript

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

LOST_CHAT_WORDS = (
    "Its earlier chat can't be found on this PC any more, so this message started a new one."
)


def is_down(session: ManagedSession) -> bool:
    """True when it has no process and no switch is about to start one. Not `is_live`, which
    stays true while a process closes."""
    return session.agent is None and (session.hold is None or session.hold.is_over)


async def settled(session: ManagedSession) -> None:
    """Wait until a process that is going has gone; at once for one that runs or is stopped."""
    while is_down(session) and (session.is_live or session.hold is not None):
        await session.wait_closed()
        await asyncio.sleep(0)  # The stop that closed it still has its last lines to run.


async def wake(manager: "SessionManager", session: ManagedSession, prompt: str) -> dict[str, Any]:
    """Start the agent's process again with `prompt` and return what send returns.

    Args:
        manager: The daemon's agents.
        session: A named manager for which is_down holds.
        prompt: The message.

    Raises:
        SessionError: It was stopped or removed meanwhile, or can't be started (see
            SessionManager.resume).
    """
    agent_id = session.record.id
    presses = session.stop_presses
    await settled(session)
    manager.session(agent_id)  # Refuses one removed meanwhile.
    refuse_stopped(session, presses)
    stops = session.stop_count
    try:
        await manager.resume(agent_id, prompt)
    except SessionError as error:
        if session.stop_count != stops:  # Its own words would say it is running.
            raise SessionError(STOPPED_WORDS) from error
        raise
    return resumed_status(session)


async def is_unsaved(record: SessionRecord) -> bool:
    """Whether a named manager's conversation was never saved by its CLI, so there is nothing
    to resume: it was just made, its chat is new, or it died before its first reply.

    False for any other agent, and whenever that can't be told: a conversation is never
    replaced because it couldn't be looked for.
    """
    if not record.named:
        return False
    if source_of(record.model) is not Source.CLAUDE:
        # The other CLIs replace a lost conversation themselves, and say so. That is wrong for
        # one that never began: this total is set once a CLI has named the conversation
        # (session/named_launch.first_total), and opening and a new chat clear it.
        return record.cli_total_usd is None
    try:
        return not await asyncio.to_thread(has_transcript, record.claude_session_id)
    except OSError as error:
        logger.warning("Can't look for %s's conversation: %s", record.id, error)
        return False


def launch_unsaved(
    manager: "SessionManager", session: ManagedSession, prompt: str, spec: LaunchSpec
) -> None:
    """Launch one for which is_unsaved holds, and tell the owner in its chat when there was a
    conversation: its transcript is gone. No await in here.

    Args:
        manager: The daemon's agents.
        session: The named manager, not running.
        prompt: The message it starts with.
        spec: How to launch it, on a fresh conversation.
    """
    record = session.record
    # Only a conversation that had a reply has cost anything: one that was just made, or died
    # before its first reply, has none. Read first: the launch starts the total over.
    had_chat = bool(record.cli_total_usd)
    session.launch(_unsaved_prompt(record, prompt), spec)
    if had_chat:
        logger.warning("The transcript of %s is gone; it started a new one", record.id)
        manager.publish(record.id, None, "note", {"text": LOST_CHAT_WORDS, "priority": "low"})


def _unsaved_prompt(record: SessionRecord, prompt: str) -> str:
    """`prompt` for the first turn of a fresh conversation: after a clear whose new
    conversation was never saved, it is told first to read its handoff doc."""
    is_claude = source_of(record.model) is Source.CLAUDE
    if not is_claude or not record.last_handoff or not Path(record.last_handoff).is_file():
        return prompt
    return f"{cleared_prompt(record.model, Path(record.last_handoff), '')}\n\n{prompt}"
