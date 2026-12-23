"""Process-lifetime guards for the daemon: one daemon per state_dir, and its CLIs die with it.

- `hold_daemon_lock` takes an exclusive byte lock on state_dir/daemon.lock for
  as long as the daemon runs. A second daemon would resume the same runs and put
  two writers on one SDK session id, which forks its transcript (session-resume
  spike). The OS drops the lock if the daemon dies.
- `join_kill_on_close_job` puts the daemon itself in a kill-on-close job (Windows job
  object, or a process group on POSIX; gpu's KillOnCloseJob), so every claude CLI it starts
  dies with it. Otherwise an orphan keeps appending to its transcript and the next resume
  loads its branch.
"""

import atexit
import contextlib
import logging
import os
import signal
import sys
import time
from pathlib import Path
from typing import BinaryIO

from analysis_chamber.gpu import KillOnCloseJob
from analysis_chamber.gpu.byte_lock import try_lock, unlock

logger = logging.getLogger(__name__)

LOCK_FILE_NAME = "daemon.lock"
GROUP_GRACE_S = 3.0  # how long agent CLIs get to exit on SIGTERM before SIGKILL


class DaemonRunningError(RuntimeError):
    """Another daemon holds state_dir/daemon.lock."""


def hold_daemon_lock(state_dir: Path) -> BinaryIO:
    """Take the daemon lock; keep the returned file open for the daemon's lifetime.

    Returns:
        The open lock file; `release_daemon_lock` frees it.

    Raises:
        DaemonRunningError: Another daemon holds it.
    """
    state_dir.mkdir(parents=True, exist_ok=True)
    handle = open(state_dir / LOCK_FILE_NAME, "a+b")  # noqa: SIM115 (held past this call)
    try:
        try_lock(handle)
    except OSError as error:
        handle.close()
        raise DaemonRunningError("an analysis-chamber daemon is already running") from error
    return handle


def release_daemon_lock(handle: BinaryIO) -> None:
    """Free the daemon lock taken by hold_daemon_lock."""
    unlock(handle)
    handle.close()


def join_kill_on_close_job() -> KillOnCloseJob | None:
    """Make this process's children die with it, for the rest of its life.

    Windows: the daemon joins a kill-on-close job; the handle is never closed, so
    Windows kills the job's processes at exit. POSIX: see _join_process_group.

    Returns:
        The job (Windows) or None; None with a warning if refused. The daemon still runs.
    """
    if sys.platform != "win32":
        _join_process_group()
        return None
    import ctypes  # noqa: PLC0415 (Windows-only)
    from ctypes import wintypes  # noqa: PLC0415

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    try:
        job = KillOnCloseJob()
        job.add(kernel32.GetCurrentProcess())
    except OSError as error:
        logger.warning("no kill-on-close job (%s); a daemon crash may orphan claude.exe", error)
        return None
    logger.info("daemon is in a kill-on-close job; its agent CLIs die with it")
    return job


def _join_process_group() -> None:
    """POSIX: lead a process group and stop it at normal exit, taking the agent CLIs along.

    SIGTERM (plain kill, systemctl stop) is turned into a normal exit so the hook runs. The hook
    flushes logging first, then stops the group's other members; the daemon lock is a file lock
    the OS frees when the process dies.
    shortcut: a SIGKILL of the daemon itself skips the exit hook (systemd's KillMode=control-group
    covers that case); upgrade to a watchdog if the daemon is ever run outside systemd.
    A daemon started from a terminal stays in the shell's group so Ctrl+C still works there.
    """
    if os.isatty(0):
        logger.warning("daemon is in a terminal; its agent CLIs may outlive a hard kill")
        return
    if os.getpgrp() != os.getpid():
        os.setpgrp()
    signal.signal(signal.SIGTERM, _exit_on_sigterm)
    atexit.register(_kill_own_group)
    logger.info("daemon leads its own process group; its agent CLIs die with it")


def _exit_on_sigterm(signum: int, frame: object) -> None:
    """Raise SystemExit so the event loop unwinds, daemon.close() runs, then the exit hook."""
    raise SystemExit(0)


def _kill_own_group() -> None:
    """Exit hook: flush logs, then stop every other process in our group; we exit normally.

    The daemon ignores SIGTERM, SIGTERMs the whole group (so only the others react), waits
    briefly, then SIGKILLs members that are still alive. We never signal ourselves, so a clean
    stop exits 0 and systemd does not count it as a failure.
    """
    logging.shutdown()
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    os.killpg(os.getpgrp(), signal.SIGTERM)
    deadline = time.monotonic() + GROUP_GRACE_S
    while _other_group_members() and time.monotonic() < deadline:
        time.sleep(0.05)
    for pid in _other_group_members():
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)


def _other_group_members() -> list[int]:
    """Live pids in our process group besides ours (Linux /proc; empty elsewhere)."""
    group, me, found = os.getpgrp(), os.getpid(), []
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            # "pid (comm) state ppid pgrp ...": comm may hold ")", so split after the last one.
            state, _ppid, pgrp = (entry / "stat").read_text().rpartition(")")[2].split()[:3]
        except (OSError, ValueError):
            continue  # exited meanwhile
        if int(pgrp) == group and int(entry.name) != me and state != "Z":  # Z: zombie, already dead
            found.append(int(entry.name))
    return found
