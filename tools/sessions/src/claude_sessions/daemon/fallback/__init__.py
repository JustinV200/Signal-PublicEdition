"""Public API of daemon.fallback: the one path off a local model that isn't up to a job.

fall_back() is the single entry; Watch calls it when a job couldn't run (run by
daemon/background/helpers.py), and the move_off_local op when a manager asks.
"""

from claude_sessions.daemon.fallback.move import fall_back
from claude_sessions.daemon.fallback.trouble import Watch

__all__ = ["Watch", "fall_back"]
