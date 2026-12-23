"""The dm worker: answers `dm_card`, and every 30 s sends waiting cards again.

`dm` starts before `sync` (workers start in name order), so it looks every second until the sync
and pairing components exist, to register the rpc early.
"""

import logging
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.dm import register_dm_rpc, tick_dms
from signal_rooms.membership.join import join_deps

log = logging.getLogger(__name__)
WAIT_FOR_SYNC_S = 1.0
TICK_EVERY_S = 30.0


class DmWorker:
    """Registers the rpc once, then ticks."""

    name = "dm"

    def __init__(self, context: DaemonContext) -> None:
        self._context = context
        self._registered = False  # the router refuses a method added twice

    def tick(self) -> None:
        """One pass; does nothing until sync and pairing are up."""
        components = self._context.components
        if components.get("sync") is None or components.get("pairing") is None:
            return
        deps = join_deps(self._context)
        if not self._registered:
            register_dm_rpc(lambda: join_deps(self._context), deps.engine.register_rpc)
            self._registered = True
        try:
            tick_dms(deps)
        except Exception:  # a bad pass must not stop the worker
            log.exception("dm: tick failed")

    def run(self, stop: threading.Event) -> None:
        """Tick until `stop` is set."""
        while not stop.wait(TICK_EVERY_S if self._registered else WAIT_FOR_SYNC_S):
            self.tick()


def make(context: DaemonContext) -> DmWorker:
    """Build the worker."""
    return DmWorker(context)
