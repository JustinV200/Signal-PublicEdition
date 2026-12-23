"""The admin worker: keeps every room's index status and name in step with its log.

`sync` starts after `admin` (workers start in name order), so the component is looked up at tick
time and nothing happens until it exists.
"""

import logging
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.membership.admin import admin_deps, reconcile_all

log = logging.getLogger(__name__)
RECONCILE_EVERY_S = 5.0


class AdminWorker:
    """Runs `reconcile_all` on a timer."""

    name = "admin"

    def __init__(self, context: DaemonContext) -> None:
        self._context = context

    def tick(self) -> None:
        """One pass; does nothing until the sync component exists."""
        if self._context.components.get("sync") is None:
            return
        try:
            reconcile_all(admin_deps(self._context))
        except Exception:  # a bad pass must not stop the worker
            log.exception("admin: reconcile failed")

    def run(self, stop: threading.Event) -> None:
        """Reconcile until `stop` is set."""
        while not stop.wait(RECONCILE_EVERY_S):
            self.tick()


def make(context: DaemonContext) -> AdminWorker:
    """Build the worker."""
    return AdminWorker(context)
