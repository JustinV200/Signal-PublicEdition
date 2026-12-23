"""Ending a keeper that hangs on (whether a pid is running lives in sleepmode.shared).

The recorded keeper pid is the venv's python.exe, which on Windows is a small launcher:
it runs the real interpreter as its child and takes the child down with it (on Linux it
is the systemd-inhibit that runs the keeper). So inside the keeper that pid is the parent
process, and ending the pid ends the keeper. The launcher's creation time is recorded
with its pid: together they name that one process, since a reused pid comes with a new
creation time.
"""

import os
import time

from sleepmode.shared import end_process, is_process_alive

EXIT_POLL_S = 0.25


def stop_keeper(pid: int, created: int | None, wait_s: float) -> None:
    """Give a keeper that was told to exit wait_s seconds, then end it if it's still running.

    Only that pid is touched, and only while its creation time still matches, so a
    reused pid is left alone (even another python from this venv, such as an MCP
    server). The caller and its parent are never touched: the keeper runs wake()
    itself, and its recorded pid is its own launcher. Never raises.

    Args:
        pid: The keeper's recorded pid (SleepState.keeper_pid).
        created: Its recorded creation time (SleepState.keeper_created). None (a state
            file from before it was recorded) means it's never ended, only waited for.
        wait_s: How long it gets to exit by itself.
    """
    if pid in (os.getpid(), os.getppid()):
        return
    deadline = time.monotonic() + wait_s
    # With the creation time, a pid already reused by another process isn't waited on.
    while is_process_alive(pid, created):
        if time.monotonic() >= deadline:
            end_process(pid, created)
            return
        time.sleep(EXIT_POLL_S)
