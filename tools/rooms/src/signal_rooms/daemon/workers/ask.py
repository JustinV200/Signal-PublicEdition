"""The ask worker: answers members' questions about our code with a read-only agent.

`ask` sorts before `sync`, so the engine isn't there yet in `make`: the thread waits for it, then
builds the service, registers the rpc methods and publishes the `ask` component, once. Without
sync (SIGNAL_ROOMS_SYNC_OFF=1) it only waits to be stopped.
"""

import threading

from signal_rooms.code.ask import AskService, register_ask_rpc, sweep_old
from signal_rooms.code.ask import sessions_call as sessions
from signal_rooms.daemon.context import DaemonContext

WAIT_FOR_SYNC_S = 1.0


class AskWorker:
    """Runs the ask service on its own thread."""

    name = "ask"

    def __init__(self, context: DaemonContext) -> None:
        self._context = context
        self._service: AskService | None = None

    def run(self, stop: threading.Event) -> None:
        """Clear a crash's leftovers, wait for sync, then serve until `stop` is set."""
        sweep_old(self._context.state_dir)
        while (engine := self._context.components.get("sync")) is None:
            if stop.wait(WAIT_FOR_SYNC_S):
                return
        if self._service is None:  # once: the router refuses a method added twice
            self._service = AskService(engine, self._context.state_dir, sessions)
            register_ask_rpc(engine, self._service)
            self._context.add_component("ask", self._service)
        self._service.run(stop)


def make(context: DaemonContext) -> AskWorker:
    """Build the worker (the service is made on its thread, once sync is up)."""
    return AskWorker(context)
