"""pair: `rcs pair`, which the owner runs at the PC to pair (or re-pair) with their phone.

Order matters: the store is made owner-only before gmcli writes the session
into it, and again after (gmcli may have recreated files) and before the first
sync fills the archive. A failed or cancelled `gmcli auth` keeps the old session
(gmcli only replaces it on success) and rcs deletes nothing, so the exit code
is passed back and nothing else runs. Pairing refuses while the daemon runs:
its `sync --follow` holds the old session and would race the new one.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rcs_tool.config import StatePaths
from rcs_tool.engine import Engine

# gmcli auth waits up to 5 min for the sign-in and 5 for the emoji; a margin on top.
AUTH_TIMEOUT_S = 15 * 60.0
# The first sync lists 50 conversations and fetches 10 messages from each.
FIRST_SYNC_TIMEOUT_S = 15 * 60.0
if os.name == "nt":
    DAEMON_RUNNING_MESSAGE = (
        "The rcs daemon is running. Stop it first (tools/rcs/unregister.ps1, or end "
        "'Signal rcs daemon' in Task Scheduler), pair, then start it again (register.ps1 -RunNow)."
    )
else:
    DAEMON_RUNNING_MESSAGE = (
        "The rcs daemon is running. Stop it first (systemctl --user stop signal-rcs.service), "
        "pair, then start it again (systemctl --user start signal-rcs.service)."
    )


class DaemonRunningError(Exception):
    """`rcs pair` was run while the daemon is running. str(error) says what to do."""

    def __init__(self) -> None:
        """No arguments: the message is fixed."""
        super().__init__(DAEMON_RUNNING_MESSAGE)


@dataclass(frozen=True)
class PairSteps:
    """The side effects around gmcli, passed in so tests can record their order.

    Attributes:
        lock_store: Makes the store owner-only (owner_acl.restrict_store).
        reset_watermark: Moves the watcher's watermark to the archive's end.
        is_daemon_running: Whether a daemon has beaten recently (service.daemon_running).
    """

    lock_store: Callable[[Path], None]
    reset_watermark: Callable[[], object]
    is_daemon_running: Callable[[], bool]


def pair(engine: Engine, paths: StatePaths, steps: PairSteps) -> int:
    """Lock the store, run `gmcli auth`, lock again, run the first sync, reset the watermark.

    Args:
        engine: Runs gmcli on this console (the emoji prints here).
        paths: Where the store is.
        steps: The ACL and watermark actions.

    Returns:
        0 on success, else the failing gmcli step's exit code.

    Raises:
        DaemonRunningError: The daemon is running; nothing was touched.
        EngineError: gmcli is missing, mismatched or timed out.
        AclError: The store couldn't be locked down.
    """
    if steps.is_daemon_running():
        raise DaemonRunningError
    steps.lock_store(paths.store)
    exit_code = engine.run_attached(["auth"], AUTH_TIMEOUT_S)
    if exit_code != 0:
        return exit_code
    steps.lock_store(paths.store)
    exit_code = engine.run_attached(["sync"], FIRST_SYNC_TIMEOUT_S)
    if exit_code != 0:
        return exit_code
    steps.reset_watermark()
    return 0
