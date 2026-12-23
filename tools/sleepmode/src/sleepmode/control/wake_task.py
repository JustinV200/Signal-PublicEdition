"""match_wake_task: make the wake task agree with a wake time. Used by sleep, wake and the
wake-time changes."""

import logging
from datetime import datetime

from sleepmode.control.deps import SleepDeps
from sleepmode.schedule import SCHEDULER_FAILURES

log = logging.getLogger(__name__)


def match_wake_task(deps: SleepDeps, wake_at: datetime | None) -> str | None:
    """Set the task for wake_at, or remove it when there's none.

    Args:
        deps: Sleep mode's collaborators (the scheduler is used).
        wake_at: When to wake, or None for no task.

    Returns:
        None, or why it couldn't be done (logged; a hung schtasks included).
    """
    try:
        if wake_at is None:
            deps.scheduler.cancel()
        else:
            deps.scheduler.schedule(wake_at)
    except SCHEDULER_FAILURES as error:
        log.warning("wake task: %s", error)
        return str(error)
    return None
