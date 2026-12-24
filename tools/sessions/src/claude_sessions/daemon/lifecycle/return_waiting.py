"""The one way back for a manager whose job was saved before its first turn.

Throttled mode can hold a new manager back before that turn. It has no conversation to resume
then, so its prompts are saved (session/turns.py). A daemon start (return_waiting),
Restart, resume, a message to it and a move to another model all go through start_saved.
"""

import logging
from typing import TYPE_CHECKING

from claude_sessions.daemon.lifecycle.reload import RELOAD_PROMPT
from claude_sessions.daemon.lifecycle.restart import RESTART_PROMPT, launch_fresh
from claude_sessions.daemon.session import (
    WAIT_MARKER,
    ManagedSession,
    SessionError,
    SessionState,
    maybe_sent_words,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

# How every message the daemon or the scheduler sends an agent by itself starts: the daemon's
# notes, helpers' reports, fired waits and schedules (scheduler actions/prompt_main.py). Never
# just "[Signal": the owner's own messages start so too ("[Signal console, phone] <name>: ...").
SIGNAL_STARTS = ("[Signal] ", "[Signal helper ", f"{WAIT_MARKER} ", "[Signal schedule] ")
STOPPED_WHILE_SENDING = "Signal stopped while sending it its first message."


def start_saved(manager: "SessionManager", session: ManagedSession, prompt: str = "") -> None:
    """Start a new conversation with exactly the saved prompts, in order, then `prompt`.

    When the first of them may already have arrived, only someone's own message starts it, and
    that message alone is sent: they have seen the text and chosen what to send.

    Args:
        manager: The daemon's agents.
        session: The agent; not live, with saved prompts.
        prompt: A message that came with the start, or "". Signal's own "carry on" is left out.

    Raises:
        SessionError: It may already have got them (the reason holds their text), or it can't
            be launched. The prompts stay saved.
        PermissionModeError: Its permission mode isn't allowed.
    """
    record = session.record
    extra = [] if prompt in ("", RESTART_PROMPT, RELOAD_PROMPT) else [prompt]
    if not record.is_sending_first:
        texts = [*record.first_prompts, *extra]
    elif extra and not prompt.startswith(SIGNAL_STARTS):
        texts = extra
    else:
        raise SessionError(maybe_sent_words(record))
    launch_fresh(manager, session, texts[0], texts[1:])
    logger.info("Put %s in line for its first turn", record.id)


def return_waiting(manager: "SessionManager") -> None:
    """Start every manager with saved first prompts, oldest first.

    One whose first prompt was being sent isn't started: it may have run. That one, and one
    that can't be launched, shows an error and keeps its prompts.

    Args:
        manager: The daemon's agents, loaded and not yet serving.
    """
    waiting = [s for s in manager.all_sessions() if s.record.first_prompts and not s.is_live]
    for session in sorted(waiting, key=lambda s: s.record.created_at):
        if session.record.is_sending_first:
            _show_error(session, session.record.error or STOPPED_WHILE_SENDING)
            continue
        try:
            start_saved(manager, session)
        except Exception as error:  # Shown on the agent; one bad one mustn't stop the daemon.
            logger.exception("Agent %s couldn't be put back in line", session.record.id)
            _show_error(session, f"It couldn't start after Signal restarted: {error}")


def _show_error(session: ManagedSession, text: str) -> None:
    """Set the error state with this text (set_state saves it)."""
    session.record.error = text
    session.set_state(SessionState.ERROR)
