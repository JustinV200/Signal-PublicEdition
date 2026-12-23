"""The pairing worker: publishes the `pairing` component and sweeps expired codes.

It doesn't poll the inbox. The inbox loop (U13a) passes `via == "pair"` items to
`context.component("pairing").handle(item)`; U13b's routes call `open_code` / `close_code`.
"""

import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.pairing import PairHost

SWEEP_EVERY_S = 5.0


class PairingWorker:
    """Calls the host's `sweep` every few seconds until stopped."""

    name = "pairing"

    def __init__(self, host: PairHost) -> None:
        self._host = host

    def run(self, stop: threading.Event) -> None:
        """Sweep until `stop` is set."""
        while not stop.wait(SWEEP_EVERY_S):
            self._host.sweep()


def make(context: DaemonContext) -> PairingWorker:
    """Build the host on the daemon's live link and publish it as the `pairing` component."""
    host = PairHost(context.link)
    context.add_component("pairing", host)
    return PairingWorker(host)
