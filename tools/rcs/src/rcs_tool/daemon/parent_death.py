"""ParentDeathGuard: the Linux stand-in for ChildJob, using prctl(PR_SET_PDEATHSIG).

The child asks the kernel to SIGKILL it when its parent dies, so a killed daemon
takes `gmcli sync` with it. The kernel follows the *thread* that started the child,
not the process: the daemon starts sync from its main loop thread, which lives as
long as the daemon. Copied from tools/analysis-chamber (gpu/job_posix.py), since
tools stay standalone. No new session: under systemd the unit's cgroup is enough.
"""

import ctypes
import functools
import os
import signal
import subprocess
from typing import Any

PR_SET_PDEATHSIG = 1  # linux/prctl.h


class ParentDeathGuard:
    """Children started with popen_kwargs() die when this process does."""

    def __init__(self) -> None:
        """Load libc now, so nothing is loaded between fork and exec."""
        self._libc = ctypes.CDLL(None, use_errno=True)

    def popen_kwargs(self) -> dict[str, Any]:
        """Popen arguments that set the parent-death signal in the child."""
        # The pid is read here, in the parent, before the fork.
        return {"preexec_fn": functools.partial(_die_with_parent, self._libc, os.getpid())}

    def adopt(self, child: subprocess.Popen) -> bool:
        """Nothing left to do: popen_kwargs() already tied the child. Always True."""
        return True


def _die_with_parent(libc: ctypes.CDLL, parent_pid: int) -> None:
    """preexec_fn: SIGKILL this child when its parent dies.

    If the parent died before the prctl call the signal never comes, so the parent
    pid is checked right after.

    Raises:
        OSError: prctl failed.
    """
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
    if os.getppid() != parent_pid:
        os.kill(os.getpid(), signal.SIGKILL)
