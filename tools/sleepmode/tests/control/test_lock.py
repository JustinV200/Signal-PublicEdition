"""Tests for the state lock, the real one (its own files, other processes and threads)."""

import subprocess
import sys
import threading
from pathlib import Path

import pytest

from sleepmode.control import lock as lock_module
from sleepmode.control.lock import BUSY, GAVE_UP, LOCKED, UNUSABLE, state_lock

HOLD = """
import sys, time
from pathlib import Path
from sleepmode.control import state_lock
with state_lock(Path(sys.argv[1]), 5) as outcome:
    print(outcome, flush=True)
    time.sleep(60)
"""


def _outcome(path: Path, timeout_s: float = 0.3, give_up=None) -> str:
    with state_lock(path, timeout_s, give_up) as outcome:
        return outcome


def test_another_processs_lock_is_busy_until_it_is_killed(tmp_path) -> None:
    path = tmp_path / "sleepmode.lock"
    holder = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(path)], stdout=subprocess.PIPE, text=True
    )
    try:
        assert holder.stdout.readline().strip() == LOCKED
        assert _outcome(path) == BUSY
        assert _outcome(path, 60, give_up=lambda: True) == GAVE_UP
    finally:
        holder.kill()
        holder.communicate(timeout=10)
    assert _outcome(path, 10) == LOCKED  # the OS dropped it; the file stays
    assert path.exists()


def test_two_threads_of_one_process_dont_share_it(tmp_path) -> None:
    path = tmp_path / "sleepmode.lock"
    seen: list[str] = []
    with state_lock(path, 1) as outcome:
        other = threading.Thread(target=lambda: seen.append(_outcome(path)))
        other.start()
        other.join(timeout=10)
    assert (outcome, seen) == (LOCKED, [BUSY])


def test_a_lock_file_that_cannot_be_opened_is_unusable(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(lock_module, "_OPEN_RETRY_S", 0.2)
    assert _outcome(tmp_path) == UNUSABLE  # a directory


@pytest.mark.parametrize("error", [PermissionError(13, "x"), OSError(37, "no locks")])
def test_only_the_platforms_held_error_means_held(tmp_path, monkeypatch, error) -> None:
    def fail(fd: int) -> None:
        raise error

    monkeypatch.setattr(lock_module, "_try_lock", fail)
    held = error.errno == lock_module._HELD_ERRNO
    assert _outcome(tmp_path / "sleepmode.lock") == (BUSY if held else UNUSABLE)
