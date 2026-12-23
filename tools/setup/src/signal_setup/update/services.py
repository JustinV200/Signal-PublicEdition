"""Signal's services around an update: what runs, stopping it, and starting it again.

What ran is saved to a file before the stop and removed after the start, so a run after a
killed one (`kill -9`, a power cut) starts it first.
"""

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from signal_setup.moved_away import away_words
from signal_setup.update.deps import POLL_S, Deps, UpdateError, run_step
from signal_setup.update.lock import checkout_lock
from signal_setup.update.record import write_json
from signal_setup.update.signals import ignore_all, signals_as_errors

STOPPED_FILE = Path(".setup") / "update-stopped.json"
_PATTERNS = ("signal.target", "signal-*.service", "signal-*.timer")
_OFF_STATES = ("inactive", "failed")
_ENDING = "deactivating"


@dataclass
class Restart:
    """What `stopped` did, for the report.

    Attributes:
        units: The units it starts again.
        problems: What went wrong starting them (already said).
    """

    units: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)


def _states(root: Path, deps: Deps) -> dict[str, str]:
    """Each of Signal's units that isn't off, and its state. One still shutting down is there.

    Raises:
        UpdateError: systemd couldn't be asked.
    """
    listing = ("systemctl", "--user", "list-units", "--all", "--full", "--plain", "--no-legend")
    code, out = deps.run((*listing, *_PATTERNS), root, False)
    if code != 0:
        raise UpdateError(f"couldn't ask systemd what runs. {out.strip()}")
    rows = [line.split() for line in out.splitlines()]  # unit, loaded, state, ...
    return {row[0]: row[2] for row in rows if len(row) > 2 and row[2] not in _OFF_STATES}


def active(root: Path, deps: Deps) -> list[str]:
    """Signal's units that are up: the target, services and timers, but none shutting down."""
    return [name for name, state in _states(root, deps).items() if state != _ENDING]


def start_first(root: Path, deps: Deps) -> list[str]:
    """Start what an update that was killed had stopped, if one was.

    Returns:
        The problems (already said). With any, the next run tries again. Nothing is started
        while Signal is off here because it moves to another PC.

    Raises:
        UpdateError: Another update is running, or what it stopped can't be read.
    """
    if away_words(root) or not (root / STOPPED_FILE).exists():
        return []
    with signals_as_errors(), checkout_lock(root):
        units = _saved(root, deps)  # read under the lock: that update may have just ended well
        if not units:
            return []
        deps.say("An earlier update was cut off, so Signal may be off.")
        return _start(root, deps, units)


@contextmanager
def stopped(root: Path, deps: Deps, restart: Restart) -> Iterator[None]:
    """Signal's services stopped, and started again however the steps inside end.

    Exactly those that ran start again, so one the owner stopped by hand stays off, and a timer's
    job waits for its own time. `restart` is filled in, also when the stop itself fails.
    """
    running = active(root, deps)
    timers = deps.scheduler.states()
    units = {name for name in running if f"{name.removesuffix('.service')}.timer" not in timers}
    restart.units = sorted(units | set(_saved(root, deps)))
    if not running and not restart.units:
        _wait_until_stopped(root, deps)  # one may still be shutting down
        yield
        return
    write_json(root / STOPPED_FILE, restart.units)
    try:
        if running:
            deps.say("Stopping Signal...")
            # All named: the stop then waits for each, not only for the target.
            run_step(root, deps, "systemctl", "--user", "stop", *running)
        _wait_until_stopped(root, deps)
        yield
    finally:
        try:
            ignore_all()  # a repeat signal must not cut the start short
        finally:  # also when one came just before that
            restart.problems = _start(root, deps, restart.units)


def _saved(root: Path, deps: Deps) -> list[str]:
    """The units an update stopped and hasn't started again, without any that are gone."""
    path = root / STOPPED_FILE
    try:
        names = [str(name) for name in json.loads(path.read_text(encoding="utf-8"))]
    except FileNotFoundError:
        return []
    except (ValueError, TypeError) as error:
        raise UpdateError(
            f"an earlier update was cut off and {path} can't be read, so Signal may be off. Run "
            "`systemctl --user start signal.target`, delete that file, then run this again."
        ) from error
    load = ("systemctl", "--user", "show", "--property=LoadState", "--value")
    return [name for name in names if deps.run((*load, name), root, False)[1] != "not-found\n"]


def _start(root: Path, deps: Deps, units: list[str]) -> list[str]:
    """Start `units`, wait until systemd has, and return what went wrong (said too)."""
    ignore_all()
    deps.say("Starting Signal...")
    # Without its dependencies the target starts nothing the owner had stopped by hand.
    start = ("systemctl", "--user", "start", "--job-mode=ignore-dependencies", *units)
    problems: list[str] = []

    def is_done(*argv: str) -> bool:
        try:
            run_step(root, deps, *argv, shown=False)
        except UpdateError as error:
            deps.say(f"WARNING: {error}")
            problems.append(str(error))
            return False
        return True

    is_done("systemctl", "--user", "daemon-reload")  # a failed one doesn't skip the start
    if not units or is_done(*start):
        (root / STOPPED_FILE).unlink(missing_ok=True)
    return problems


def _wait_until_stopped(root: Path, deps: Deps) -> None:
    """Return once none of Signal's units runs or is still shutting down.

    Raises:
        UpdateError: One still is after stop_wait_s.
    """
    deadline = time.monotonic() + deps.stop_wait_s
    while still := _states(root, deps):
        if time.monotonic() >= deadline:
            raise UpdateError(f"these didn't stop in time: {', '.join(still)}")
        time.sleep(POLL_S)
