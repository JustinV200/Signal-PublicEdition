"""Telling a profile that's open from a stale lock, and preparing a Linux profile."""

import socket
import subprocess
import sys

import pytest

from browser_tool.backends import BackendError, is_profile_locked
from browser_tool.backends.profile_lock import prepare_linux_profile

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="Linux's SingletonLock")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows' lockfile")
def test_the_windows_lockfile_marks_a_profile_in_use(tmp_path):
    assert not is_profile_locked(tmp_path)
    (tmp_path / "lockfile").write_text("")
    assert is_profile_locked(tmp_path)


@pytest.fixture
def profile(tmp_path):
    folder = tmp_path / "profile-under-test"
    folder.mkdir(mode=0o755)
    return folder


@posix_only
def test_a_running_browser_locks_the_profile(profile):
    # A live process whose command line names the profile, as Chromium's does.
    code = "import time; time.sleep(30)"
    browser = subprocess.Popen([sys.executable, "-c", code, str(profile)])
    try:
        (profile / "SingletonLock").symlink_to(f"{socket.gethostname()}-{browser.pid}")
        assert is_profile_locked(profile)
        with pytest.raises(BackendError, match="already open"):
            prepare_linux_profile(profile)
        assert (profile / "SingletonLock").is_symlink()
    finally:
        browser.kill()
        browser.wait()


@posix_only
@pytest.mark.parametrize(
    ("target", "is_cleared"),
    [
        ("{host}-{dead}", False),  # Chromium recovers from this by itself
        ("another-host-{dead}", True),  # and not from this
        ("garbage", False),
        (None, False),
    ],
    ids=["dead", "other-host", "malformed", "no-link"],
)
def test_a_stale_or_missing_lock_does_not_block_a_launch(profile, target, is_cleared):
    ended = subprocess.Popen([sys.executable, "-c", ""])
    ended.wait()
    lock = profile / "SingletonLock"
    if target is not None:
        lock.symlink_to(target.format(host=socket.gethostname(), dead=ended.pid))

    assert not is_profile_locked(profile)
    prepare_linux_profile(profile)

    assert profile.stat().st_mode & 0o777 == 0o700
    assert lock.is_symlink() == (target is not None and not is_cleared)
