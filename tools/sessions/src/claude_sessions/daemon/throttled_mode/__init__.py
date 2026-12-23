"""Public API of claude_sessions.daemon.throttled_mode: fewer agents at once while it is on."""

from claude_sessions.daemon.throttled_mode.mode import (
    DEFAULT_AGENTS,
    MAX_AGENTS,
    THROTTLED_MODE_EVENT,
    ThrottledMode,
)

__all__ = ["DEFAULT_AGENTS", "MAX_AGENTS", "THROTTLED_MODE_EVENT", "ThrottledMode"]
