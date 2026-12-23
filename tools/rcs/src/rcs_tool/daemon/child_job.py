"""ChildJob: a Windows kill-on-close job, so `gmcli sync --follow` dies with the daemon.

The daemon stops sync itself only on a normal exit. When it's killed instead
(unregister.ps1, Task Manager, a crash), gmcli would keep running orphaned:
the T0 check saw exactly that. Python's venv launcher kills only its direct
child, since its own job lets grandchildren break away silently. So each sync
child is assigned to a job with JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE that only
the daemon holds a handle to; when the daemon's process ends, Windows closes
the handle and kills the child. Copied from tools/sessions (daemon/job_object.py),
since tools stay standalone, but here the child is assigned, not the daemon.
"""

import ctypes
import logging
import os
import subprocess
from ctypes import wintypes
from typing import Any

log = logging.getLogger(__name__)

JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS = 9
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
# OpenProcess rights AssignProcessToJobObject needs.
PROCESS_SET_QUOTA = 0x0100
PROCESS_TERMINATE = 0x0001


class _BasicLimitInformation(ctypes.Structure):
    """JOBOBJECT_BASIC_LIMIT_INFORMATION (winnt.h)."""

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


class _IoCounters(ctypes.Structure):
    """IO_COUNTERS (winnt.h)."""

    _fields_ = [
        (name, ctypes.c_uint64)
        for name in (
            "ReadOperationCount",
            "WriteOperationCount",
            "OtherOperationCount",
            "ReadTransferCount",
            "WriteTransferCount",
            "OtherTransferCount",
        )
    ]


class _ExtendedLimitInformation(ctypes.Structure):
    """JOBOBJECT_EXTENDED_LIMIT_INFORMATION (winnt.h)."""

    _fields_ = [
        ("BasicLimitInformation", _BasicLimitInformation),
        ("IoInfo", _IoCounters),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class ChildJob:
    """One kill-on-close job for this process's children. Its handle is never closed on purpose:
    it must live exactly as long as the process."""

    def __init__(self) -> None:
        """Create the job. On failure (or off Windows) adopt() just logs; sync still runs."""
        self._job: int | None = _create_job() if os.name == "nt" else None

    def popen_kwargs(self) -> dict[str, Any]:
        """No extra Popen arguments: the job takes the child after it starts."""
        return {}

    def adopt(self, child: subprocess.Popen) -> bool:
        """Put `child` in the job so it dies when this process does.

        Returns:
            True when it's in the job; False (logged) when it couldn't be.
        """
        if self._job is None:
            log.warning("no kill-on-close job; gmcli sync may outlive a killed daemon")
            return False
        kernel32 = _kernel32()
        process = kernel32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_TERMINATE, False, child.pid)
        if not process:
            return _warn("OpenProcess")
        try:
            if not kernel32.AssignProcessToJobObject(
                wintypes.HANDLE(self._job), wintypes.HANDLE(process)
            ):
                return _warn("AssignProcessToJobObject")
        finally:
            kernel32.CloseHandle(wintypes.HANDLE(process))
        return True


def _create_job() -> int | None:
    """A new job with KILL_ON_JOB_CLOSE set, or None (logged) on failure."""
    kernel32 = _kernel32()
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        _warn("CreateJobObjectW")
        return None
    limits = _ExtendedLimitInformation()
    limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    is_set = kernel32.SetInformationJobObject(
        wintypes.HANDLE(job),
        JOB_OBJECT_EXTENDED_LIMIT_INFORMATION_CLASS,
        ctypes.byref(limits),
        ctypes.sizeof(limits),
    )
    if not is_set:
        _warn("SetInformationJobObject")
        return None
    return job


def _kernel32() -> ctypes.CDLL:  # a WinDLL; that name doesn't exist off Windows
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.OpenProcess.restype = wintypes.HANDLE
    return kernel32


def _warn(call: str) -> bool:
    """Log a failed Win32 call with its error and report failure."""
    log.warning(
        "%s failed (%s); gmcli sync may outlive a killed daemon",
        call,
        ctypes.WinError(ctypes.get_last_error()),
    )
    return False
