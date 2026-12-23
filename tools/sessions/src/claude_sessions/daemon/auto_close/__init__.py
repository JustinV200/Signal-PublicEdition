"""Public API of claude_sessions.daemon.auto_close: closing quiet managers."""

from claude_sessions.daemon.auto_close.closer import SECONDS_PER_HOUR, AutoCloser
from claude_sessions.daemon.auto_close.eligibility import CloseFacts, close_blocker

__all__ = ["SECONDS_PER_HOUR", "AutoCloser", "CloseFacts", "close_blocker"]
