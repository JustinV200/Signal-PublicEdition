"""Start, restart and join the daemon's background workers.

Each module in `daemon/workers/` exposes `make(context) -> Worker | None`. A worker that raises
is logged and restarted until the daemon stops.
"""

import importlib
import logging
import pkgutil
import threading
from collections.abc import Iterable
from types import ModuleType
from typing import Protocol

from signal_rooms.daemon.context import DaemonContext

logger = logging.getLogger(__name__)

WORKERS_PACKAGE = "signal_rooms.daemon.workers"
RESTART_DELAY_S = 5.0
JOIN_TIMEOUT_S = 10.0


class Worker(Protocol):
    """A background job: `run` returns once `stop` is set."""

    name: str

    def run(self, stop: threading.Event) -> None:
        """Do the work until `stop` is set."""


def discover_worker_modules(package: str = WORKERS_PACKAGE) -> list[ModuleType]:
    """Import every public module of `package`, sorted by name.

    Raises:
        RuntimeError: A module has no `make`.
    """
    root = importlib.import_module(package)
    names = sorted(
        info.name for info in pkgutil.iter_modules(root.__path__) if not info.name.startswith("_")
    )
    modules = [importlib.import_module(f"{package}.{name}") for name in names]
    for module in modules:
        if not callable(getattr(module, "make", None)):
            raise RuntimeError(f"{module.__name__} has no make(context)")
    return modules


def start_workers(
    modules: Iterable[ModuleType],
    context: DaemonContext,
    stop: threading.Event,
    restart_delay_s: float = RESTART_DELAY_S,
) -> list[threading.Thread]:
    """Call each module's `make` and run its worker on a daemon thread.

    Returns:
        The started threads (none for a module whose `make` returned None).

    Raises:
        Exception: Whatever a `make` raises, after stopping and joining the workers started so far.
    """
    threads: list[threading.Thread] = []
    for module in modules:
        try:
            worker = module.make(context)
        except BaseException:
            # Don't leave the already-started workers running while the daemon fails to start.
            stop.set()
            join_workers(threads)
            raise
        if worker is None:
            continue
        thread = threading.Thread(
            target=_run_forever, args=(worker, stop, restart_delay_s), name=worker.name, daemon=True
        )
        thread.start()
        threads.append(thread)
    return threads


def join_workers(threads: Iterable[threading.Thread], timeout_s: float = JOIN_TIMEOUT_S) -> None:
    """Wait for the worker threads to end (call after `stop` is set); each gets `timeout_s`."""
    for thread in threads:
        thread.join(timeout_s)
        if thread.is_alive():
            logger.warning("worker %s didn't stop within %.0f s", thread.name, timeout_s)


def _run_forever(worker: Worker, stop: threading.Event, restart_delay_s: float) -> None:
    """Run the worker; if it raises, log it and run it again after the delay."""
    while not stop.is_set():
        try:
            worker.run(stop)
            return
        except Exception:
            logger.exception("worker %s crashed; restarting", worker.name)
            stop.wait(restart_delay_s)
