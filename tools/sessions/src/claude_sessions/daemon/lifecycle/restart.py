"""Restarting an agent whose CLI is gone: from its transcript, or from its handoff doc.

Backs the `restart` and `ensure_main` ops and main's keeper (spec 7.1, 7.2).
The agent keeps its id, parent and children either way:
- Normally its Claude session is resumed from the transcript (SessionManager.resume).
- last_handoff (set by daemon.context's clear) stays on the record for good, so
  it is only used while it still is the agent's state: the current conversation
  has no reply from the model yet (the process died right after the clear, or
  nothing was written), is still the one the doc was written
  from, or can't be resumed. Then a fresh Claude session starts in the same
  folder and is told to read the doc.
- One whose job was saved before its first turn gets that job (return_waiting.py).
- An adopted session that can't be controlled (still driven through its live
  adapter) is always resumed, so it is taken over, never restarted on the live
  adapter.
"""

import asyncio
import logging
import uuid
from collections.abc import Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.context import HANDOFF_REQUEST_START, doc_in_prompt
from claude_sessions.daemon.session import (
    SWITCHING_WORDS,
    ManagedSession,
    SessionError,
    refuse_room_relaunch,
    refuse_stopped,
    session_status,
)
from claude_sessions.models import Source, source_of
from claude_sessions.repos import (
    RepoNotFoundError,
    read_conversation_turns,
    require_inside_roots,
)

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

LOCAL_SESSION_PREFIX = "ses_"
RESTART_PROMPT = (
    "The daemon restarted your session after its process exited. Carry on with what you were doing."
)


def handoff_restart_prompt(path: Path) -> str:
    """The first prompt of the fresh session that restarts an agent from its handoff doc.

    Args:
        path: The agent's latest handoff doc.
    """
    return (
        "The daemon restarted your session after its process exited. "
        f"Read your handoff doc at {path} and continue the task from it."
    )


async def restart_agent(manager: "SessionManager", agent_id: str) -> dict[str, Any]:
    """Start a stopped or crashed agent again, resuming its conversation where it can.

    Waits first while a crashed CLI is still being closed.

    Args:
        manager: The daemon's agents.
        agent_id: The agent to restart.

    Returns:
        The agent's status (state "working").

    Raises:
        SessionError: No such agent, it is running, its folder is outside the repo
            roots, or (no handoff) its transcript can't be resumed (see
            SessionManager.resume).
    """
    session = manager.session(agent_id)
    if session.hold is not None:  # Before any wait: the switch starts its own processes.
        raise SessionError(SWITCHING_WORDS)
    refuse_room_relaunch(session.record)
    presses = session.stop_presses
    await session.wait_closed()
    refuse_stopped(session, presses)
    _refuse_running(session)
    if session.record.first_prompts:  # It never began, so there is nothing to carry on with.
        return await manager.resume(agent_id, RESTART_PROMPT)
    handoff = _usable_handoff(session)
    if handoff is None or _keeps_own_conversation(session):
        return await manager.resume(agent_id, RESTART_PROMPT)
    claude_id = session.record.claude_session_id
    has_moved_past = await asyncio.to_thread(_has_moved_past, claude_id, handoff)
    refuse_stopped(session, presses)
    if has_moved_past:
        try:
            return await manager.resume(agent_id, RESTART_PROMPT)
        except SessionError as error:
            # Refused before anything started, so the doc is what's left to go on.
            logger.warning(
                "Can't resume %s, replacing conversation %s from its handoff: %s",
                agent_id,
                claude_id,
                "(private)" if session.record.is_private else error,
            )
    refuse_stopped(session, presses)
    # Looked up again: a refused resume of an adopted record replaces the session.
    return _start_from_handoff(manager, manager.session(agent_id), handoff)


def _keeps_own_conversation(session: ManagedSession) -> bool:
    """A local or Codex conversation is kept by its own CLI, so there is no transcript to
    compare the doc with: a saved one is resumed, and holds the doc's text already."""
    source = source_of(session.record.model)
    if source is Source.CODEX:  # A thread's id looks like any other; resume says if it's gone.
        return True
    saved = session.record.claude_session_id or ""
    return source is Source.LOCAL and saved.startswith(LOCAL_SESSION_PREFIX)


def _start_from_handoff(
    manager: "SessionManager", session: ManagedSession, handoff: Path
) -> dict[str, Any]:
    """Start a fresh Claude session for the agent and tell it to read the handoff doc."""
    # Again, since restart_agent awaited: another restart may have got there first.
    _refuse_running(session)
    launch_fresh(manager, session, _restart_from_doc_prompt(session.record.model, handoff))
    return session_status(session, 0)


def launch_fresh(
    manager: "SessionManager",
    session: ManagedSession,
    prompt: str,
    more: Sequence[str] | None = None,
) -> None:
    """Launch an agent that isn't live on a new conversation, in its own folder.

    Args:
        manager: The daemon's agents.
        session: The agent.
        prompt: Its first message.
        more: See ManagedSession.launch.

    Raises:
        SessionError: Its folder is outside the repo roots, or its model is refused.
        PermissionModeError: Its permission mode isn't allowed.
    """
    record = session.record
    # agents.json is data from disk, so its folder gets the same check as a caller's.
    try:
        cwd = require_inside_roots(record.repo_path, manager.repo_roots)
    except RepoNotFoundError as error:
        raise SessionError(str(error)) from error
    spec = LaunchSpec(cwd, record.model, record.permission_mode, session_id=str(uuid.uuid4()))
    # No await between the is_live check and launch, so no other restart can slip in.
    # Set before launch, which saves the record; a launch that is refused must not lose the old id.
    previous, record.claude_session_id = record.claude_session_id, spec.session_id
    try:
        session.launch(prompt, spec, more=more)
    except Exception:
        record.claude_session_id = previous
        raise


def _restart_from_doc_prompt(model: str | None, handoff: Path) -> str:
    """handoff_restart_prompt for Claude, which reads the file; the doc's text otherwise."""
    if source_of(model) is Source.CLAUDE:
        return handoff_restart_prompt(handoff)
    doc = handoff.read_text(encoding="utf-8", errors="replace")
    return f"The daemon restarted your session after its process exited. {doc_in_prompt(doc)}"


def _refuse_running(session: ManagedSession) -> None:
    """Raise SessionError when the agent is live or switching models."""
    if session.hold is not None:
        raise SessionError(SWITCHING_WORDS)
    if session.is_live:
        raise SessionError(f"Agent {session.record.id} is running; there is nothing to restart.")


def _usable_handoff(session: ManagedSession) -> Path | None:
    """The agent's latest handoff doc, or None: none written, deleted, or not controllable."""
    if not session.can_control or not session.record.last_handoff:
        return None
    path = Path(session.record.last_handoff)
    return path if path.is_file() else None


def _has_moved_past(claude_session_id: str, handoff: Path) -> bool:
    """True when the current conversation holds more than the handoff doc does.

    Reads the transcript, so call it off the event loop.
    """
    turns = read_conversation_turns(claude_session_id)
    if turns is None or not turns.has_reply:
        return False
    if not turns.last_prompt.startswith(HANDOFF_REQUEST_START):
        return True
    # The last thing asked was a handoff. A doc written since is this conversation's own, so
    # the clear was on its way; an older doc means that request failed and nothing was cleared.
    return turns.last_prompt_at is not None and handoff.stat().st_mtime < turns.last_prompt_at
