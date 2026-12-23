"""Workers start from discovered modules, restart after a crash and stop with the daemon."""

import threading
import time
from types import SimpleNamespace

from signal_rooms.daemon.worker_runner import join_workers, start_workers


class _Flaky:
    """Raises on its first run, then waits for stop."""

    name = "flaky"

    def __init__(self) -> None:
        self.runs = 0

    def run(self, stop: threading.Event) -> None:
        self.runs += 1
        if self.runs == 1:
            raise RuntimeError("boom")
        stop.wait()


def test_crash_restarts_none_starts_nothing_and_stop_joins():
    flaky = _Flaky()
    modules = [SimpleNamespace(make=lambda _context: flaky), SimpleNamespace(make=lambda _c: None)]
    stop = threading.Event()
    threads = start_workers(modules, None, stop, restart_delay_s=0.01)
    assert len(threads) == 1
    deadline = time.monotonic() + 5
    while flaky.runs < 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert flaky.runs == 2
    stop.set()
    join_workers(threads, timeout_s=5)
    assert not threads[0].is_alive()
