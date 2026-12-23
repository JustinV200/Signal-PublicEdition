"""End a child and everything it started, so a hung grandchild can't hold its output open.

Windows: a job object holds the child and what it starts. Elsewhere: a process group.
"""

import contextlib
import os
import signal
import subprocess
import sys

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = (wintypes.LPVOID, wintypes.LPCWSTR)
    _kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    _kernel32.TerminateJobObject.argtypes = (wintypes.HANDLE, wintypes.UINT)
    _kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

# For subprocess.Popen: no window on Windows, a group of its own elsewhere.
SPAWN_OPTIONS = (
    {"creationflags": subprocess.CREATE_NO_WINDOW}
    if sys.platform == "win32"
    else {"process_group": 0}
)


class ProcessTree:
    """A started child and its descendants."""

    def __init__(self, process: subprocess.Popen) -> None:
        self._process = process
        self._job = None
        if sys.platform == "win32":
            self._job = _kernel32.CreateJobObjectW(None, None)
            # Fails only if the child is already gone; `kill` then still ends the child itself.
            _kernel32.AssignProcessToJobObject(self._job, int(process._handle))

    def kill(self) -> None:
        """End all of them. Safe when they're already gone."""
        if sys.platform == "win32":
            _kernel32.TerminateJobObject(self._job, 1)
        else:
            with contextlib.suppress(ProcessLookupError, PermissionError):  # already ended
                os.killpg(self._process.pid, signal.SIGKILL)
        self._process.kill()

    def close(self) -> None:
        """Let go of the job; it ends nothing."""
        if self._job:
            _kernel32.CloseHandle(self._job)
            self._job = None
