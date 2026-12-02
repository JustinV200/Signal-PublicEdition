"""Public API of signal_console.updates: the public edition's update button (spec
refdocs/specs/public-update-button/spec.md).

UpdateService checks, applies and undoes updates; run_update_checks is the
server's 6-hour timer; ConsoleRestarter restarts the server after an update.
"""

from signal_console.updates.check import UPSTREAM_URL
from signal_console.updates.poststeps import PostStepTools, real_post_tools
from signal_console.updates.restart import ConsoleRestarter
from signal_console.updates.scheduler import run_update_checks
from signal_console.updates.service import UpdateBusy, UpdateService
from signal_console.updates.state import BLOCKED, ERROR, UPDATE_FILE

__all__ = [
    "BLOCKED",
    "ERROR",
    "UPDATE_FILE",
    "UPSTREAM_URL",
    "ConsoleRestarter",
    "PostStepTools",
    "UpdateBusy",
    "UpdateService",
    "real_post_tools",
    "run_update_checks",
]
