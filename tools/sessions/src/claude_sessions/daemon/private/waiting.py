"""Starting a private job that waits for its local model (daemon.background.private_waiting)."""

import logging
from typing import TYPE_CHECKING, Any

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.lifecycle import RESTART_PROMPT
from claude_sessions.daemon.session import ManagedSession, SessionError, session_status
from claude_sessions.daemon.session.private.launch import why_unavailable

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)


def is_waiting(session: ManagedSession) -> bool:
    """Whether this is a private job that should start by itself once it can."""
    job = session.record.private
    return job is not None and job.waiting_for is not None and not session.is_live


async def try_start(manager: "SessionManager", session: ManagedSession) -> None:
    """Start the job if its model is there now; else note why it still waits."""
    job = session.record.private
    why = await why_unavailable(session.record.model)
    if not is_waiting(session):  # Stopped or started while the server was asked.
        return
    if why is not None:
        if job.waiting_for != why:
            job.waiting_for = why
            manager.save_private()
        return
    start(manager, session)


def start(manager: "SessionManager", session: ManagedSession) -> None:
    """Launch a job whose first prompt never arrived, as a new conversation.

    A failure leaves the prompt on the record; only a missing model makes it wait again.
    """
    record, job = session.record, session.record.private
    spec = LaunchSpec(
        manager.contained(record.repo_path),
        record.model,
        record.permission_mode,
        # Never used yet, or not for this prompt: the id the job already shows.
        session_id=record.claude_session_id,
    )
    job.waiting_for, job.is_held = None, False
    try:
        session.launch(job.first_prompt, spec)
    except SessionError:
        job.waiting_for = "it couldn't be started"
        manager.save_private()
        raise
    logger.info("Started private job %s", record.id)


def resume_unstarted(
    manager: "SessionManager", session: ManagedSession, prompt: str
) -> dict[str, Any]:
    """What resume does for a job that never got its first prompt: send both.

    Raises:
        SessionError: It is running already.
    """
    if session.is_live:
        raise SessionError(f"Session {session.record.id} is already running; use send instead.")
    job = session.record.private
    if prompt != RESTART_PROMPT:  # "Carry on" means nothing to a job that never began.
        job.first_prompt = f"{job.first_prompt}\n\n{prompt}"
    start(manager, session)
    return session_status(session, 0)
