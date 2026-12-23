"""run_daemon: `scheduler daemon`, the long-running process that fires items.

At start it takes `.state/daemon.lock` (one daemon at a time; the OS frees the lock if the
process dies, so a crash never leaves a stale lock) and writes a fresh write token (D14),
then ticks every few seconds until stopped. A second thread follows the sessions daemon's
event stream for the agent triggers (triggers/signal), posting to the engine. It logs to
stderr, when there is one, and to `.state/daemon.log`.
"""

import logging
import sys
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from signal_scheduler.actions import action_runners
from signal_scheduler.client import DaemonClient, run_tool
from signal_scheduler.config import load_settings
from signal_scheduler.daemon.engine import Daemon
from signal_scheduler.daemon.execute import DaemonDeps
from signal_scheduler.store import LockTimeoutError, file_lock, write_new_token
from signal_scheduler.triggers.signal import follow_sessions

log = logging.getLogger(__name__)

LOCK_FILE_NAME = "daemon.lock"
LOG_FILE_NAME = "daemon.log"
LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s: %(message)s"
TICK_S = 5.0
EXIT_ALREADY_RUNNING = 1
EXIT_BAD_CONFIG = 2
START_LOCK_WAIT_S = 2.0


def run_daemon(state_dir: Path, stop: threading.Event | None = None) -> int:
    """Run the daemon until `stop` is set (or the process is ended).

    Args:
        state_dir: The scheduler's .state folder.
        stop: Set to end the loop; None runs until the process ends.

    Returns:
        0 when stopped, EXIT_ALREADY_RUNNING if another daemon holds the lock,
        EXIT_BAD_CONFIG (logged) if config.toml is invalid.

    Raises:
        OSError: The token or the lock file couldn't be written.
    """
    _configure_logging(state_dir)
    try:
        settings = load_settings()
    except ValueError as error:
        # The logon task runs under pythonw: without this log line it would die silently.
        log.error("not starting: %s", error)
        return EXIT_BAD_CONFIG
    try:
        # A short wait, so `scheduler check` holding the lock for a moment can't stop a start.
        with file_lock(state_dir / LOCK_FILE_NAME, wait_s=START_LOCK_WAIT_S):
            write_new_token(state_dir)
            deps = DaemonDeps(state_dir, settings, DaemonClient(), run_tool, action_runners())
            daemon, stop = Daemon(deps), stop or threading.Event()
            feed_args = (deps.sessions, daemon.post_event, stop)
            threading.Thread(target=follow_sessions, args=feed_args, daemon=True).start()
            log.info("scheduler daemon started")
            serve(daemon, stop)
    except LockTimeoutError:
        log.error("another scheduler daemon is already running")
        return EXIT_ALREADY_RUNNING
    return 0


def is_daemon_running(state_dir: Path) -> bool:
    """True while a daemon holds `.state/daemon.lock` (`scheduler check` asks this).

    It takes the lock for a moment when it's free; a daemon starting right then waits
    START_LOCK_WAIT_S for it.

    Raises:
        OSError: The lock file couldn't be opened.
    """
    try:
        with file_lock(state_dir / LOCK_FILE_NAME, wait_s=0):
            return False
    except LockTimeoutError:
        return True


def serve(
    daemon: Daemon, stop: threading.Event, clock: Callable[[], datetime] | None = None
) -> None:
    """Tick at once (the catch-up run), then every TICK_S until `stop` is set.

    A failed tick is logged and the next one tries again, so one bad item or a full
    disk never ends the daemon.
    """
    clock = clock or (lambda: datetime.now().astimezone())
    while True:
        try:
            daemon.tick(clock())
        except Exception:
            log.exception("a scheduler tick failed; trying again next tick")
        if stop.wait(TICK_S):
            return


def _configure_logging(state_dir: Path) -> None:
    handlers: list[logging.Handler] = []
    if sys.stderr is not None:  # pythonw (the logon task) has no stderr
        handlers.append(logging.StreamHandler())
    state_dir.mkdir(parents=True, exist_ok=True)
    handlers.append(logging.FileHandler(state_dir / LOG_FILE_NAME, mode="a", encoding="utf-8"))
    logging.basicConfig(level=logging.INFO, format=LOG_FORMAT, handlers=handlers)
