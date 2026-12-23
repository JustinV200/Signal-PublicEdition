"""stop_command and kill_marked, on processes this test starts under made-up ids."""

import os
import subprocess
import sys
import time
import uuid

import psutil
import pytest
from support.acp_harness import only_new_processes

from claude_sessions.processes import RUN_MARKER_ENV, kill_marked, marked, stop_command

SLEEP = "import time; time.sleep(120)"
# Starts a child in a session of its own, says its pid and waits.
PARENT = (
    "import subprocess, sys, time;"
    f"child = subprocess.Popen([sys.executable, '-c', {SLEEP!r}], start_new_session=True);"
    "print(child.pid, flush=True); time.sleep(120)"
)


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)


def _start(code: str, run_id: str | None) -> subprocess.Popen:
    env = {key: value for key, value in os.environ.items() if key != RUN_MARKER_ENV}
    if run_id is not None:
        env[RUN_MARKER_ENV] = run_id
    return subprocess.Popen(
        [sys.executable, "-c", code],
        env=env,
        stdout=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )


def _wait_marked(pid: int, run_id: str) -> None:
    """A process that just started shows no environment for a moment."""
    deadline = time.monotonic() + 5
    while pid not in [process.pid for process in marked.marked_processes({run_id})]:
        assert time.monotonic() < deadline, "the child never showed up as marked"
        time.sleep(0.05)


def test_stop_command_refuses_unmarked_pid():
    run_id = f"u3a-test-{uuid.uuid4().hex}"
    plain, other = _start(SLEEP, None), _start(SLEEP, f"{run_id}-other")
    mine = _start(SLEEP, run_id)
    try:
        _wait_marked(mine.pid, run_id)
        for process in (plain, other):
            assert not stop_command(process.pid, run_id)
            assert process.poll() is None
        assert not stop_command(0, run_id)
        assert stop_command(mine.pid, run_id)
        mine.wait(10)
        assert stop_command(mine.pid, run_id)  # Already gone.
    finally:
        for process in (plain, other, mine):
            process.kill()
            process.wait()


def test_one_empty_look_is_not_trusted(monkeypatch):
    class Starting:
        killed = False
        pid = -1

        def kill(self) -> None:
            self.killed = True

    process = Starting()
    looks = [[], [process]]  # Unreadable right after it starts, then found; gone once killed.
    monkeypatch.setattr(marked, "marked_processes", lambda _ids: looks.pop(0) if looks else [])
    assert kill_marked({"u3a-test-made-up"})
    assert process.killed and not looks


def test_itself_and_its_parents_are_never_killed(monkeypatch):
    killed = []

    class Marked:
        def __init__(self, pid: int) -> None:
            self.pid = pid

        def kill(self) -> None:
            killed.append(self.pid)

    family = [Marked(os.getpid()), *(Marked(p.pid) for p in psutil.Process().parents())]
    other = Marked(-1)
    monkeypatch.setattr(
        marked, "marked_processes", lambda _ids: [*family, *([] if killed else [other])]
    )
    assert kill_marked({"u3a-test-made-up"})
    assert killed == [-1] and len(family) > 1


@pytest.mark.skipif(sys.platform == "win32", reason="Linux process sessions")
def test_setsid_child_is_killed():
    run_id = f"u3a-test-{uuid.uuid4().hex}"
    parent = _start(PARENT, run_id)
    try:
        child = psutil.Process(int(parent.stdout.readline()))
        assert kill_marked({run_id})
        parent.wait(10)
        assert not child.is_running() or child.status() == psutil.STATUS_ZOMBIE
    finally:
        parent.kill()
        parent.wait()
        kill_marked({run_id})
