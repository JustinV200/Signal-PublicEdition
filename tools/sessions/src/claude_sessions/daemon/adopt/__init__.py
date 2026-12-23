"""Public API of claude_sessions.daemon.adopt: adopting a session open elsewhere (spec 7.3).

The SessionManager finds the live session in Claude Code's registry and wraps
it in a ManagedSession whose adapter is a LiveAdapter: messages go to the
session's inbox as a peer, and replies are read from its transcript one block
at a time (plan D11). See README.md.
"""

from claude_sessions.daemon.adopt.errors import AdoptError, AdoptInboxError
from claude_sessions.daemon.adopt.live_agent import ClaudeDirs, LiveAdapter, LiveAdoptedAgent
from claude_sessions.daemon.adopt.open_elsewhere import (
    refuse_if_open_elsewhere,
    refuse_record_open_elsewhere,
)
from claude_sessions.daemon.adopt.registry import (
    LiveSession,
    find_live_session,
    list_live_sessions,
    live_summary,
)

# The first message an adopted session gets when the caller sends none: it tells the
# session what happened and gives main a line about what it is doing.
ADOPTED_NOTICE = (
    "Signal's main agent adopted this session as one of its managers and may send you "
    "jobs here. Reply in one line with what you're working on now."
)

__all__ = [
    "ADOPTED_NOTICE",
    "AdoptError",
    "AdoptInboxError",
    "ClaudeDirs",
    "LiveAdapter",
    "LiveAdoptedAgent",
    "LiveSession",
    "find_live_session",
    "list_live_sessions",
    "live_summary",
    "refuse_if_open_elsewhere",
    "refuse_record_open_elsewhere",
]
