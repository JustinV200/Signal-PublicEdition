"""The wip worker: shares this member's work in progress with the room's full-trust members.

It needs the `sync` component. Workers start in name order and `sync` sorts before `wip`, so
the engine is there in `make`; if sync is off (SIGNAL_ROOMS_SYNC_OFF=1) this worker is off too.
"""

import logging
import threading

from signal_rooms.code.bundle import WipService, register_handlers
from signal_rooms.daemon.context import DaemonContext

logger = logging.getLogger(__name__)


class WipWorker:
    """Runs the WIP service on its own thread."""

    name = "wip"

    def __init__(self, service: WipService) -> None:
        self._service = service

    def run(self, stop: threading.Event) -> None:
        """Serve until `stop` is set."""
        self._service.run(stop)


def make(context: DaemonContext) -> WipWorker | None:
    """Build the service on the sync engine, answer its frames, publish it; None if sync is off."""
    engine = context.components.get("sync")
    if engine is None:
        logger.warning("WIP sharing is off: sync isn't running")
        return None
    service = WipService(engine, context.state_dir, context.identity.identity_public_key)
    register_handlers(engine, service)
    context.add_component("wip", service)
    return WipWorker(service)
