"""ViewerPresence: tells the sessions daemon whether a desktop or phone page is open (plan D8).

A page counts while it has an open SSE stream (server/events.py reports the
count). The daemon sends approvals to the console's cards while a "present"
report is fresh (90 s), else to the desktop dialog. So the value is sent on
every change, when the bridge (re)connects (a restarted daemon forgot it), and
every HEARTBEAT_S. One loop sends every report, so they arrive in order and the
last one sent is always the current value.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from signal_console.agents.client import DaemonError

HEARTBEAT_S = 30.0

# Sends one `viewers {present}` report to the daemon.
Report = Callable[[bool], Awaitable[Any]]

log = logging.getLogger(__name__)


class ViewerPresence:
    """Whether any page is open, reported to the daemon on change and as a heartbeat."""

    def __init__(self, report: Report) -> None:
        """Wire the reporter.

        Args:
            report: Sends `viewers {present}`, e.g. via DaemonClient.call.
        """
        self._report = report
        self._is_present = False
        self._wake = asyncio.Event()

    def listeners_changed(self, count: int) -> None:
        """The number of open SSE streams changed (EventHub's callback).

        Args:
            count: How many are open now.
        """
        is_present = count > 0
        if is_present != self._is_present:
            self._is_present = is_present
            self._wake.set()

    def resend(self) -> None:
        """Report the current value now (the daemon may have restarted and forgotten it)."""
        self._wake.set()

    async def run(self) -> None:
        """Send a report on every wake and every HEARTBEAT_S, until cancelled."""
        while True:
            # A timeout is the heartbeat.
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._wake.wait(), HEARTBEAT_S)
            self._wake.clear()
            try:
                await self._report(self._is_present)
            except (DaemonError, OSError) as error:
                # The next change or heartbeat tries again; the bridge logs the daemon being down.
                log.debug("couldn't report viewer presence: %s", error)
            except Exception:
                # A bug here must not stop the console server (it runs in serve's gather).
                log.exception("the viewer presence report broke; trying again on the next wake")
