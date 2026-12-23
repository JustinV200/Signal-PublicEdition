"""The report worker: sends our join report to room members and keeps theirs.

It publishes the `report` component for the routes. `sync` and `pairing` are looked up at tick
time, because workers start in name order and `report` comes before `sync`; the `join_report`
rpc method is registered once, on the first tick that finds them.
"""

import logging
import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.membership.join import join_deps
from signal_rooms.membership.report import METHOD, ReportService

log = logging.getLogger(__name__)
TICK_EVERY_S = 5.0


class ReportWorker:
    """Runs one report pass on a timer."""

    name = "report"

    def __init__(self, context: DaemonContext, service: ReportService) -> None:
        self._context = context
        self._service = service
        self._rpc_registered = False

    def tick(self) -> None:
        """One pass; does nothing until sync and pairing are up."""
        components = self._context.components
        if components.get("sync") is None or components.get("pairing") is None:
            return
        if not self._rpc_registered:  # once: the router refuses a method added twice
            join_deps(self._context).engine.register_rpc(METHOD, self._service.handle)
            self._rpc_registered = True
        try:
            self._service.tick()
        except Exception:  # one failed pass must not stop the worker
            log.exception("report: tick failed")

    def run(self, stop: threading.Event) -> None:
        """Tick until `stop` is set."""
        while not stop.wait(TICK_EVERY_S):
            self.tick()


def make(context: DaemonContext) -> ReportWorker:
    """Publish the `report` component and build the worker."""
    service = ReportService(lambda: join_deps(context), context.state_dir)
    context.add_component("report", service)
    return ReportWorker(context, service)
