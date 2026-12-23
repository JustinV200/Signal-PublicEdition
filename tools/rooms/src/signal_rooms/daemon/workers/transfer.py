"""The transfer worker: fetches other members' file versions and places them, and serves chunks.

Workers are made in name order (`files`, `pairing`, `sync`, `transfer`), so the `files` and `sync`
components exist when this one is made. Each worker thread starts right after its own `make`, so
the sync inbox is live a moment before `chunk` is registered here: a chunk frame in that window
gets "not supported here" (one offense). That is accepted. Without the `sync` worker (proof scripts
set SIGNAL_ROOMS_SYNC_OFF=1) there is nothing to do.
"""

import threading

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.files.transfer import TransferRunner, chunk_registration

TICK_S = 1.0


class TransferWorker:
    """Ticks the transfer runner once a second."""

    name = "transfer"

    def __init__(self, runner: TransferRunner) -> None:
        self._runner = runner

    def run(self, stop: threading.Event) -> None:
        """Tick every room until `stop` is set."""
        while not stop.wait(TICK_S):
            self._runner.tick_all(stop)


def make(context: DaemonContext) -> TransferWorker | None:
    """Build the runner, register the `chunk` frame and publish `transfer` (None: no sync)."""
    sync, files = context.components.get("sync"), context.components.get("files")
    if sync is None or files is None:
        return None
    runner = TransferRunner(context.state_dir, files.for_room, sync)
    sync.register("chunk", chunk_registration(runner.index))
    context.add_component("transfer", runner)
    return TransferWorker(runner)
