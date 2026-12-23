"""A started command, really run: its exit code is reported (k06 chaining), a timeout kills
the whole process tree (k05 review: `uv` died, its child lived on), and overlapping runs
of one command get their own logs."""

import ctypes
import os
import select
import sys
import threading
import time
from collections.abc import Callable
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

import pytest

from signal_scheduler.actions.command import end_words
from signal_scheduler.actions.command.background import KEEP_LOGS, new_log_file, start_process

NOW = datetime(2026, 12, 15, 12, 0)
# The parent starts a child that writes its own pid to a file at once, then both sleep a minute.
# The rename makes the file appear only once the pid is all there.
CHILD = (
    "import os, pathlib, sys, time; new = pathlib.Path(sys.argv[1] + '.new'); "
    "new.write_text(str(os.getpid())); new.replace(sys.argv[1]); time.sleep(60)"
)
TREE = (
    "import subprocess, sys, time\n"
    f"subprocess.Popen([sys.executable, '-c', {CHILD!r}, sys.argv[1]])\n"
    "time.sleep(60)\n"
)
# Long enough for both to start on a busy PC.
TREE_TIMEOUT_S = 15.0
GONE_WAIT_S = 10.0
SYNCHRONIZE = 0x00100000  # the Windows right to wait on a process


def _start(
    tmp_path, code: str, timeout_s: float, *args: str
) -> tuple[threading.Event, list[tuple[int, bool]]]:
    """Start `code`; the event is set when it ends, after (exit code, timed out) is listed."""
    ended: list[tuple[int, bool]] = []
    done = threading.Event()

    def on_exit(returncode: int, timed_out: bool) -> None:
        ended.append((returncode, timed_out))
        done.set()

    argv = [sys.executable, "-c", code, *args]
    start_process(argv, new_log_file(tmp_path / "logs", "job", NOW), timeout_s, on_exit)
    return done, ended


def _run(tmp_path, code: str, timeout_s: float, *args: str) -> tuple[int, bool]:
    done, ended = _start(tmp_path, code, timeout_s, *args)
    assert done.wait(30)
    return ended[0]


def _watch(pid: int) -> Callable[[float], bool]:
    """Hold on to the running process `pid`, so a reused id can't stand in for it.

    Returns:
        (seconds) -> whether that process ended within them.
    """
    if sys.platform != "win32":
        descriptor = os.pidfd_open(pid)
        return lambda seconds: bool(select.select([descriptor], [], [], seconds)[0])
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    handle = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    assert handle, f"couldn't open process {pid}: error {ctypes.get_last_error()}"
    return lambda seconds: kernel32.WaitForSingleObject(handle, int(seconds * 1000)) == 0


def _wait_for_pid(marker: Path, done: threading.Event) -> int:
    """The child's pid, as soon as it has written it; fails if the run ends first."""
    while not marker.exists() and not done.is_set():
        time.sleep(0.05)
    assert marker.exists(), "the child never started before the run ended"
    return int(marker.read_text())


@pytest.mark.parametrize(
    ("code", "result", "words"),
    [
        ("pass", "ran", "allowed command job finished (exit code 0)"),
        ("raise SystemExit(3)", "failed", "allowed command job exited with code 3"),
    ],
    ids=["exit-0", "exit-3"],
)
def test_the_exit_code_is_reported(tmp_path, code, result, words) -> None:
    returncode, timed_out = _run(tmp_path, code, 30)

    assert end_words("job", returncode, timed_out) == (result, words)


def test_a_timeout_kills_the_whole_tree(tmp_path) -> None:
    marker = tmp_path / "child-pid"

    done, ended = _start(tmp_path, TREE, TREE_TIMEOUT_S, str(marker))
    has_exited = _watch(_wait_for_pid(marker, done))  # while the child still runs
    assert done.wait(60)
    [(returncode, timed_out)] = ended

    assert timed_out and end_words("job", returncode, timed_out)[0] == "failed"
    assert has_exited(GONE_WAIT_S), "the child outlived the timeout"


def test_overlapping_runs_get_their_own_logs_and_old_ones_go(tmp_path) -> None:
    logs = [new_log_file(tmp_path, "job", NOW) for _ in range(KEEP_LOGS + 3)]
    for path in logs:
        path.write_text("output", encoding="utf-8")
    new_log_file(tmp_path, "job", NOW)

    assert len(set(logs)) == len(logs)  # one second, still one file each
    assert len(list(tmp_path.glob("job-*.log"))) == KEEP_LOGS - 1
