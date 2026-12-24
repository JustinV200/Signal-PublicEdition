"""Public API of daemon.waits: agents' waits, each backed by a scheduler item (spec 7.18, D14).

The scheduler runs every trigger; the daemon keeps which agent owns which wait, shows open
waits in the tree and ends them when their agent is removed.
"""

from claude_sessions.daemon.waits.change import WaitChange
from claude_sessions.daemon.waits.ending import TellAgent
from claude_sessions.daemon.waits.link import SchedulerError, SchedulerLink
from claude_sessions.daemon.waits.registry import WaitRegistry
from claude_sessions.daemon.waits.request import WaitError, WaitRequest

__all__ = [
    "SchedulerError",
    "SchedulerLink",
    "TellAgent",
    "WaitChange",
    "WaitError",
    "WaitRegistry",
    "WaitRequest",
]
