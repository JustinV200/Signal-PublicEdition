"""Errors from adopting and driving a live session; the daemon reports them as refusals."""

from claude_sessions.daemon.session import SessionError


class AdoptError(SessionError):
    """A live session can't be adopted or driven: not found, stale, refused or unsupported."""


class AdoptInboxError(AdoptError):
    """A message couldn't be delivered to the live session's inbox."""
