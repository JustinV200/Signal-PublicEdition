"""Process helpers for the proof scripts: is it alive, wait for exit, kill a hung one safely, and
tie everything a script starts to its own life.

Standard library only (ctypes on Windows). `kill_if_hung` only kills a process whose executable
name matches, so a pid the OS reused for something else is never touched.
"""

import contextlib
import os
import signal
import sys
import time
from pathlib import Path

POLL_S = 0.1
SYNCHRONIZE = 0x00100000  # Windows access right to wait on a process
WAIT_TIMEOUT = 0x102
PROCESS_TERMINATE = 0x0001
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
IMAGE_BUFFER_CHARS = 1024
KILL_WAIT_S = 5
JOB_EXTENDED_LIMIT_CLASS = 9  # JobObjectExtendedLimitInformation (winnt.h)
JOB_KILL_ON_CLOSE = 0x00002000


def is_alive(pid: int) -> bool:
    """True while a process with this pid exists (os.kill(pid, 0) would kill it on Windows)."""
    if sys.platform != "win32":
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
        return True
    import ctypes

    handle = ctypes.windll.kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not handle:
        return False
    try:
        return ctypes.windll.kernel32.WaitForSingleObject(handle, 0) == WAIT_TIMEOUT
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)


def wait_for_exit(pid: int, timeout_s: float) -> bool:
    """Wait up to `timeout_s` for the process to exit; True when it has."""
    deadline = time.monotonic() + timeout_s
    while is_alive(pid) and time.monotonic() < deadline:
        time.sleep(POLL_S)
    return not is_alive(pid)


def process_image(pid: int) -> str | None:
    """The running executable's file name, or None when it can't be read (or on other systems)."""
    if sys.platform == "win32":
        return _windows_image(pid)
    if sys.platform.startswith("linux"):
        try:
            return Path(os.readlink(f"/proc/{pid}/exe")).name
        except OSError:
            return None
    return None


def _windows_image(pid: int) -> str | None:
    """QueryFullProcessImageNameW for a pid; None on any failure."""
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return None
    try:
        buffer = ctypes.create_unicode_buffer(IMAGE_BUFFER_CHARS)
        size = wintypes.DWORD(IMAGE_BUFFER_CHARS)
        if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
            return None
        return Path(buffer.value).name
    finally:
        kernel32.CloseHandle(handle)


def force_kill(pid: int) -> None:
    """End a process at once; a process that's already gone is not an error."""
    if sys.platform != "win32":
        with contextlib.suppress(ProcessLookupError):
            os.kill(pid, signal.SIGKILL)
        return
    import ctypes
    from ctypes import wintypes

    kernel32 = ctypes.windll.kernel32
    kernel32.OpenProcess.restype = wintypes.HANDLE
    handle = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid)
    if not handle:
        return  # gone already, or not ours to end
    try:
        kernel32.TerminateProcess(handle, 1)
    finally:
        kernel32.CloseHandle(handle)


def kill_if_hung(pid: int, image_name: str, wait_s: float) -> bool:
    """Wait `wait_s` for the process to exit; if it hasn't, kill it only when it is `image_name`.

    Returns True when the process is gone. An unreadable or different image is left running
    (the pid may have been reused), with a warning line for the unreadable case.
    """
    if wait_for_exit(pid, wait_s):
        return True
    image = process_image(pid)
    if image is None:
        print(f"warning: can't read the image of pid {pid}; not killing it")
        return False
    if image.casefold() != image_name.casefold():
        return False
    force_kill(pid)
    return wait_for_exit(pid, KILL_WAIT_S)


def kill_children_with_me() -> bool:
    """Put this process in a Windows job that kills everything it started when it dies.

    No BREAKAWAY_OK, so a child asking to leave the job (the sessions daemon's launcher does) is
    refused and dies with us too. The handle is never closed: it lives as long as the process.
    Does nothing on other systems.

    Returns:
        False (with a warning) when the job couldn't be set up.
    """
    if sys.platform != "win32":
        return True
    import ctypes
    from ctypes import wintypes

    class BasicLimits(ctypes.Structure):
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

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    limits = ExtendedLimits()
    limits.BasicLimitInformation.LimitFlags = JOB_KILL_ON_CLOSE
    job = kernel32.CreateJobObjectW(None, None)
    if (
        job
        and kernel32.SetInformationJobObject(
            job, JOB_EXTENDED_LIMIT_CLASS, ctypes.byref(limits), ctypes.sizeof(limits)
        )
        and kernel32.AssignProcessToJobObject(job, kernel32.GetCurrentProcess())
    ):
        return True
    error = ctypes.WinError(ctypes.get_last_error())
    print(f"warning: no kill-on-close job ({error}); a killed run can leave processes behind")
    return False
