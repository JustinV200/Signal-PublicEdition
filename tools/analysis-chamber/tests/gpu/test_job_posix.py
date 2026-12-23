"""POSIX kill-on-close job: a child and its grandchild die when the job closes."""

import os
import signal
import subprocess
import sys
import time

import pytest

from analysis_chamber.gpu import KillOnCloseJob

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX process groups")

SLEEPER = "import time; time.sleep(60)"
# Starts a grandchild, prints its pid, then sleeps.
CHILD = (
    "import subprocess, sys\n"
    f"g = subprocess.Popen([sys.executable, '-c', '{SLEEPER}'])\n"
    "print(g.pid, flush=True)\n"
    f"{SLEEPER}\n"
)
DEATH_TIMEOUT_S = 10


def _is_gone(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    return False


def test_child_and_grandchild_die_when_job_closes() -> None:
    # PR_SET_PDEATHSIG itself (a hard-killed parent) can't be exercised here; this covers close().
    job = KillOnCloseJob()
    child = subprocess.Popen(
        [sys.executable, "-c", CHILD], stdout=subprocess.PIPE, text=True, **job.popen_kwargs()
    )
    grandchild_pid = int(child.stdout.readline())
    job.add(job.process_id(child))
    job.close()
    assert child.wait(timeout=DEATH_TIMEOUT_S) == -signal.SIGKILL
    deadline = time.monotonic() + DEATH_TIMEOUT_S
    while not _is_gone(grandchild_pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert _is_gone(grandchild_pid)
