"""The sync worker: publishes `sync` and `room_content`, runs the inbox loop and the ticker.

The inbox loop runs on this worker's own thread; the ticker (every outbound send) on a second
thread that stops with it. Components are looked up lazily because workers start in name order
(`files`, `pairing`, `sync`): `room_content` is added here, and the files worker reads it at tick
time. Set SIGNAL_ROOMS_SYNC_OFF=1 (proof scripts that drive the sidecar inbox themselves) to run
no sync worker at all.
"""

import logging
import os
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.sync import InboxLoop, SyncEngine

logger = logging.getLogger(__name__)

SYNC_OFF_ENV = "SIGNAL_ROOMS_SYNC_OFF"
TICKER_JOIN_S = 10.0


class SyncWorker:
    """Runs the inbox loop here and the ticker on a helper thread."""

    name = "sync"

    def __init__(self, engine: SyncEngine, inbox: InboxLoop) -> None:
        self._engine = engine
        self._inbox = inbox

    def run(self, stop: threading.Event) -> None:
        """Serve until `stop` is set; the ticker is stopped and joined on the way out."""
        local = threading.Event()
        ticker = threading.Thread(
            target=self._engine.ticker.run, args=(local,), name="sync-ticker", daemon=True
        )
        ticker.start()
        try:
            self._inbox.run(stop)
        finally:
            local.set()
            ticker.join(TICKER_JOIN_S)


def make(context: DaemonContext) -> SyncWorker | None:
    """Build the engine on the daemon's link, publish it, and return the worker (None if off)."""
    if os.environ.get(SYNC_OFF_ENV) == "1":
        logger.warning("sync is OFF (%s=1): rooms won't sync", SYNC_OFF_ENV)
        return None
    pairing = lambda: context.components.get("pairing")  # noqa: E731
    engine = SyncEngine(context.identity, context.state_dir, context.link, pairing)
    context.add_component("sync", engine)
    context.add_component("room_content", engine.content)
    return SyncWorker(engine, InboxLoop(context.link, engine, pairing))
