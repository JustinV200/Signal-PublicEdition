"""The child guard: a sync child must die when the daemon is killed (T0 found gmcli orphaned).

The test holds a handle (Linux: a pidfd) to the child, so a reused pid can't fool it.
"""

import ctypes
import os
import select
import signal
import subprocess
import sys
from ctypes import wintypes

import pytest

# Stands in for the daemon: starts and adopts a long sleeper as the loop does, prints its
# pid, waits for the test, then dies without cleanup. The sleeper gets no console, like
# gmcli: a shared console would close and kill it anyway, hiding an orphan. Its std handles
# are null so it doesn't hold the test's pipes.
DAEMON_SCRIPT = """
import os, subprocess, sys
from rcs_tool.config import NO_WINDOW
from rcs_tool.daemon.child_guard import make_child_guard
guard = make_child_guard()
child = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(60)"],
    creationflags=NO_WINDOW,
    stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
    **guard.popen_kwargs(),
)
assert guard.adopt(child)
print(child.pid, flush=True)
sys.stdin.readline()
os._exit(1)
"""
EXIT_WAIT_S = 10.0
SYNCHRONIZE = 0x00100000
WAIT_OBJECT_0 = 0


@pytest.mark.skipif(os.name != "nt", reason="job objects are Windows-only")
def test_adopted_child_dies_when_daemon_is_killed() -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
    kernel32.WaitForSingleObject.restype = wintypes.DWORD
    kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)

    daemon = subprocess.Popen(
        [sys.executable, "-c", DAEMON_SCRIPT],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert daemon.stdout is not None and daemon.stdin is not None
        child_pid = int(daemon.stdout.readline())
        # The daemon is still waiting, so the child is alive and the handle pins it.
        handle = kernel32.OpenProcess(SYNCHRONIZE, False, child_pid)
        assert handle
        try:
            daemon.stdin.close()  # the daemon now exits without cleanup
            daemon.wait(EXIT_WAIT_S)
            wait_ms = int(EXIT_WAIT_S * 1000)
            assert kernel32.WaitForSingleObject(handle, wait_ms) == WAIT_OBJECT_0
        finally:
            kernel32.CloseHandle(handle)
    finally:
        if daemon.poll() is None:
            daemon.kill()


@pytest.mark.skipif(not sys.platform.startswith("linux"), reason="PR_SET_PDEATHSIG is Linux-only")
def test_child_dies_when_daemon_is_killed_on_linux() -> None:
    daemon = subprocess.Popen(
        [sys.executable, "-c", DAEMON_SCRIPT],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert daemon.stdout is not None
        # The daemon is still waiting, so the child is alive and the pidfd pins it.
        pidfd = os.pidfd_open(int(daemon.stdout.readline()))
        try:
            daemon.send_signal(signal.SIGKILL)
            daemon.wait(EXIT_WAIT_S)
            # A pidfd turns readable when its process exits.
            exited = select.select([pidfd], [], [], EXIT_WAIT_S)[0]
            if not exited:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)  # don't leave the sleeper
            assert exited
        finally:
            os.close(pidfd)
    finally:
        if daemon.poll() is None:
            daemon.kill()
