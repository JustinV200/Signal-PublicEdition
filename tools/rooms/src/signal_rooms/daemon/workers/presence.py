"""The presence worker: publishes `presence` and ticks it once a second.

It starts before `sync` (workers start in name order), so it polls quickly for the engine and
registers its frames: a peer's frame that arrives before that counts as an offense against them.
"""

import os
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.daemon.workers.sync import SYNC_OFF_ENV
from signal_rooms.presence import PresenceService

SYNC_POLL_S = 0.1
TICK_EVERY_S = 1.0


class PresenceWorker:
    """Registers the frames, then ticks until stopped."""

    name = "presence"

    def __init__(self, context: DaemonContext, service: PresenceService) -> None:
        self._context = context
        self._service = service
        self._registered = False  # a crashed worker is run again; frames register once

    def run(self, stop: threading.Event) -> None:
        """Serve until `stop` is set, then say goodbye."""
        if os.environ.get(SYNC_OFF_ENV) == "1":
            stop.wait()
            return
        while not self._registered and not stop.is_set():
            engine = self._context.components.get("sync")
            if engine is None:
                stop.wait(SYNC_POLL_S)
                continue
            self._service.register(engine)
            self._registered = True
        while not stop.wait(TICK_EVERY_S):
            self._service.tick()
        self._service.close()


def make(context: DaemonContext) -> PresenceWorker:
    """Build the service, publish it as `presence` and return the worker."""
    service = PresenceService(
        lambda: context.components.get("sync"),
        lambda: context.components.get("chat"),
        context.state_dir,
        context.identity.identity_public_key,
    )
    context.add_component("presence", service)
    return PresenceWorker(context, service)
