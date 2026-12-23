"""Stop signals as an ordinary error, so the "start Signal again" step always runs.

A terminal closing (SIGHUP), `kill` (SIGTERM) and Ctrl+C (SIGINT) would otherwise end the
update while Signal is stopped. The first one raises StopSignal; after it, all are ignored so
a repeat can't cut the restart short.
"""

import signal
from collections.abc import Iterator
from contextlib import contextmanager

from signal_setup.update.deps import UpdateError

_NAMES = ("SIGINT", "SIGTERM", "SIGHUP")


class StopSignal(UpdateError):
    """The update was told to stop."""


def ignore_all() -> None:
    """Ignore the stop signals from now on (until `signals_as_errors` ends)."""
    for number in _numbers():
        signal.signal(number, signal.SIG_IGN)


def _numbers() -> list[signal.Signals]:
    return [getattr(signal, name) for name in _NAMES if hasattr(signal, name)]


def _raise_stop(number: int, _frame: object) -> None:
    ignore_all()
    raise StopSignal(f"stopped by {signal.Signals(number).name}")


@contextmanager
def signals_as_errors() -> Iterator[None]:
    """Turn the stop signals into StopSignal for the block, then restore the old handlers.

    Handlers can only be set from the main thread; elsewhere the block just runs.
    """
    try:
        old = {number: signal.signal(number, _raise_stop) for number in _numbers()}
    except ValueError:
        yield
        return
    try:
        yield
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)


class StopWatch:
    """Which stop signal came while `deferring`, if any."""

    def __init__(self) -> None:
        self.name: str | None = None

    def check(self) -> None:
        """Raise StopSignal when a signal came meanwhile."""
        if self.name:
            raise StopSignal(f"stopped by {self.name}")


@contextmanager
def deferring() -> Iterator[StopWatch]:
    """Note the stop signals for the block instead of acting on them; the caller `check`s after."""
    watch = StopWatch()

    def note(number: int, _frame: object) -> None:
        watch.name = signal.Signals(number).name

    try:
        old = {number: signal.signal(number, note) for number in _numbers()}
    except ValueError:
        yield watch
        return
    try:
        yield watch
    finally:
        for number, handler in old.items():
            signal.signal(number, handler)
