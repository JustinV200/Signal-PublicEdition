"""The run lock against a real status check (Linux; Windows runs use run.ps1's own)."""

import sys
import threading

import pytest

from jobhunt_tool.run.lock import is_locked, take_run_lock

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="flock")


def test_a_status_check_does_not_stop_a_run_and_a_run_does(tmp_path):
    import fcntl
    import os

    path = tmp_path / "run.lock"
    path.touch()
    handle = path.open("rb")
    fcntl.flock(handle, fcntl.LOCK_SH)
    release = threading.Timer(1.0, handle.close)
    release.start()

    held = take_run_lock(path)
    release.join()

    assert held is not None
    assert is_locked(path)
    assert take_run_lock(path, wait_s=0.2) is None
    os.close(held)
    assert not is_locked(path)
