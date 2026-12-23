"""POSIX stand-in for the Windows kill-on-close job: process groups plus PR_SET_PDEATHSIG.

Part of analysis_chamber.gpu (selected by job_object.py off Windows). Children start in their
own session (so the group id is the child's pid) and, on Linux, ask the kernel to SIGKILL them
when this process dies, so a hard-killed `analysis-chamber gpu` wrapper cannot leave its GPU
child running after the lock frees. close() SIGKILLs each group, grandchildren included.
"""

from __future__ import annotations

import contextlib
import ctypes
import functools
import os
import signal
import subprocess
import sys

PR_SET_PDEATHSIG = 1  # linux/prctl.h


def _die_with_parent(parent_pid: int) -> None:
    """preexec_fn: SIGKILL this child when its parent dies (Linux only; a no-op elsewhere).

    The kernel tracks the thread that created the child, and only this direct child is
    covered (grandchildren die via close()'s group kill). If the parent died before the
    prctl call the signal never comes, so the parent pid is checked right after.

    Raises:
        OSError: prctl failed.
    """
    if not sys.platform.startswith("linux"):
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
    if os.getppid() != parent_pid:
        os.kill(os.getpid(), signal.SIGKILL)


class KillOnCloseJob:
    """Processes added here die on close() or, for the direct child, when this process dies."""

    def __init__(self) -> None:
        """Start with no processes."""
        self._groups: list[int] = []

    @staticmethod
    def popen_kwargs() -> dict:
        """Popen arguments that put the child in its own group and tie its life to ours."""
        parent_pid = os.getpid()  # read here, in the parent, before the fork
        return {
            "start_new_session": True,
            "preexec_fn": functools.partial(_die_with_parent, parent_pid),
        }

    @staticmethod
    def process_id(child: subprocess.Popen) -> int:
        """What add() takes for a started child: its pid."""
        return child.pid

    def add(self, pid: int) -> None:
        """Track a child started with popen_kwargs(); its pid is its group id."""
        self._groups.append(pid)

    def close(self) -> None:
        """SIGKILL every tracked group that is still alive."""
        for group in self._groups:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(group, signal.SIGKILL)
        self._groups.clear()
