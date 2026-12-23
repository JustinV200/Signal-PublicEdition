"""pdeathsig_exec: runs claude so the kernel kills it when the sessions daemon dies (Linux).

Usage: python -I pdeathsig_exec.py <claude> [claude args...], with the daemon's pid in
SIGNAL_SESSIONS_DAEMON_PID (set by build_options, so it is the real daemon even if
the launcher's own parent has already died).

Sets PR_SET_PDEATHSIG to SIGKILL, then execs claude (the setting survives exec).
The signal fires when the thread that spawned this process exits. The daemon
spawns claude from the asyncio event loop, which runs in its main thread, so
that is the daemon's lifetime. If the daemon already died before the call, the
signal would never come, so the parent pid is checked right after.
Linux only: other platforms have no prctl.
Stdlib only: it runs before any of the tool's code is imported.
"""

import ctypes
import os
import signal
import sys

PR_SET_PDEATHSIG = 1
DAEMON_PID_ENV = "SIGNAL_SESSIONS_DAEMON_PID"


def main(argv: list[str]) -> None:
    """Arm the death signal and exec claude; exits 1 if the daemon is already gone.

    Args:
        argv: [claude path, claude arguments...].

    Raises:
        OSError: prctl or exec failed.
    """
    pid_text = os.environ.get(DAEMON_PID_ENV)
    if pid_text is None:
        # Not a daemon launch (the SDK's `-v` version check has no env): nothing to guard.
        os.execv(argv[0], argv)
    daemon_pid = int(pid_text)
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
    if os.getppid() != daemon_pid:
        sys.exit(1)
    os.execv(argv[0], argv)


if __name__ == "__main__":
    main(sys.argv[1:])
