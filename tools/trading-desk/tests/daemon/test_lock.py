"""Daemon lock: a second holder is refused until the first releases (runs on Windows and POSIX)."""

import pytest

from trading_desk.daemon.lock import DaemonRunningError, hold_daemon_lock, release_daemon_lock


def test_second_daemon_refused_until_release(tmp_path):
    first = hold_daemon_lock(tmp_path)
    with pytest.raises(DaemonRunningError):
        hold_daemon_lock(tmp_path)
    release_daemon_lock(first)
    release_daemon_lock(hold_daemon_lock(tmp_path))
