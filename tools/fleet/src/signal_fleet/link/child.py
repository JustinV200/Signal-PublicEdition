"""A child that dies when fleet does, however fleet dies, so `tailscale serve` never outlives it.

A small copy of rcs's daemon/child_job.py and parent_death.py, since tools stay standalone.
"""

import ctypes
import functools
import os
import signal
import subprocess
from ctypes import wintypes
from typing import Any

from signal_fleet.errors import FleetError

EXTENDED_LIMIT_INFORMATION_CLASS = 9
LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001
PR_SET_PDEATHSIG = 1  # linux/prctl.h


def start_tied(argv: list[str], **popen: Any) -> subprocess.Popen:
    """Popen `argv`, killed by the system once this process is gone.

    Raises:
        OSError: it couldn't be started.
        FleetError: it couldn't be tied to this process (it's killed first).
    """
    if os.name != "nt":
        # Loaded here, not between fork and exec. Start it from a thread that lives as long
        # as the child should: the kernel follows the thread.
        libc = ctypes.CDLL(None, use_errno=True)
        tie = functools.partial(_die_with_parent, libc, os.getpid())
        return subprocess.Popen(argv, preexec_fn=tie, **popen)
    child = subprocess.Popen(argv, creationflags=subprocess.CREATE_NO_WINDOW, **popen)
    if not _put_in_job(child.pid):
        child.kill()
        child.wait()
        raise FleetError(f"couldn't tie {argv[0]} to this process")
    return child


def _die_with_parent(libc: ctypes.CDLL, parent_pid: int) -> None:
    if libc.prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_PDEATHSIG) failed")
    # The parent may have died before the call, and then no signal ever comes.
    if os.getppid() != parent_pid:
        os.kill(os.getpid(), signal.SIGKILL)


class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", ctypes.c_int64),
        ("PerJobUserTimeLimit", ctypes.c_int64),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _BasicLimits),
        ("IoInfo", ctypes.c_uint64 * 6),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


@functools.cache
def _job() -> tuple[Any, int | None]:
    """kernel32 and one kill-on-close job. Its handle is never closed: it lasts as we do."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.OpenProcess.restype = wintypes.HANDLE
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return kernel32, None
    limits = _ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = LIMIT_KILL_ON_JOB_CLOSE
    is_set = kernel32.SetInformationJobObject(
        wintypes.HANDLE(job),
        EXTENDED_LIMIT_INFORMATION_CLASS,
        ctypes.byref(limits),
        ctypes.sizeof(limits),
    )
    return kernel32, job if is_set else None


def _put_in_job(pid: int) -> bool:
    kernel32, job = _job()
    if job is None:
        return False
    process = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, pid)
    if not process:
        return False
    try:
        return bool(
            kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), wintypes.HANDLE(process))
        )
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(process))
