"""Refusing to resume a Claude session that VS Code or a terminal has open."""

import asyncio
from collections.abc import Callable, Mapping

from claude_sessions.daemon.adopt.live_agent import ClaudeDirs
from claude_sessions.daemon.adopt.registry import list_live_sessions
from claude_sessions.daemon.lookup import find_live_on
from claude_sessions.daemon.session import ManagedSession, SessionError, SessionRecord
from claude_sessions.models import Source, source_of


async def refuse_if_open_elsewhere(claude_session_id: str, is_ours: Callable[[], bool]) -> None:
    """Refuse to resume a session another process has open: two writers fork its transcript.

    Args:
        claude_session_id: The session about to be resumed.
        is_ours: Whether a live agent of this daemon holds it (those are in the registry too,
            and the caller refuses them itself). Asked after the registry is read.

    Raises:
        SessionError: Claude Code's registry shows the session open (VS Code, a terminal).
    """
    sessions_dir = ClaudeDirs.default().sessions_dir
    live = await asyncio.to_thread(list_live_sessions, sessions_dir)
    if not is_ours() and any(entry.session_id == claude_session_id for entry in live):
        raise SessionError(
            f"Claude session {claude_session_id} is open in VS Code or a terminal; "
            "adopt it instead, or close it there first."
        )


async def refuse_record_open_elsewhere(
    record: SessionRecord, sessions: Mapping[str, ManagedSession]
) -> None:
    """refuse_if_open_elsewhere for a record; only Claude keeps a registry of open sessions."""
    if source_of(record.model) is not Source.CLAUDE:
        return
    claude_id = record.claude_session_id
    await refuse_if_open_elsewhere(
        claude_id, lambda: find_live_on(sessions.values(), claude_id) is not None
    )
