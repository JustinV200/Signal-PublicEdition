"""The daemon's stop signals: a second signal landing inside the first must not hang it."""

import asyncio
import signal
import threading
from types import SimpleNamespace

from signal_rooms.daemon import main

WAIT_S = 2


class InterruptedEvent(threading.Event):
    """An Event whose first `set` gets a SIGTERM while it holds its lock, which isn't reentrant."""

    def __init__(self) -> None:
        super().__init__()
        self.lock = threading.Lock()
        self.signalled_inside = self.deadlocked = False

    def set(self) -> None:
        if not self.lock.acquire(timeout=WAIT_S):
            self.deadlocked = True  # a real set() would wait here forever
            super().set()
            return
        try:
            if not self.signalled_inside:
                self.signalled_inside = True
                signal.raise_signal(signal.SIGTERM)
        finally:
            self.lock.release()
        super().set()


def test_a_second_sigterm_during_the_first_still_stops(tmp_path, monkeypatch):
    """Under `uv run` in systemd the daemon gets SIGTERM twice; the second interrupted
    `Event.set` inside the handler, and the stop timed out after 90 s."""

    async def close() -> None:
        pass

    async def start_server(*_args) -> SimpleNamespace:
        asyncio.get_running_loop().call_later(0.1, signal.raise_signal, signal.SIGTERM)
        return SimpleNamespace(port=1, close=close)

    monkeypatch.setattr(main, "start_server", start_server)
    before = {number: signal.getsignal(number) for number in (signal.SIGINT, signal.SIGTERM)}
    stop = InterruptedEvent()
    try:
        asyncio.run(main._serve_api(SimpleNamespace(state_dir=tmp_path), {}, stop))
    finally:
        for number, old in before.items():
            signal.signal(number, old)
    assert stop.is_set() and stop.signalled_inside and not stop.deadlocked
