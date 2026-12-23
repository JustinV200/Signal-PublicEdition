"""Running programs, keeping folders private and reading the repo's files."""

import stat
import sys
import time

import pytest

from signal_backup import proc
from signal_backup.engine import scan_repo
from signal_backup.errors import BackupError, NotFinished
from signal_backup.private import make_private_dir

# A child that leaves a grandchild holding its output, as a hung helper of git would.
GRANDCHILD = "import sys, time; time.sleep(6); open(sys.argv[1], 'w').close()"
CHILD = f"""
import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", {GRANDCHILD!r}, sys.argv[1]])
time.sleep(float(sys.argv[2]))
"""


@pytest.mark.parametrize("child_lives_s", [0, 30])
def test_time_limit_ends_the_whole_tree(tmp_path, child_lives_s):
    marker = tmp_path / "grandchild-survived"
    command = [sys.executable, "-c", CHILD, str(marker), str(child_lives_s)]
    started = time.monotonic()

    with pytest.raises(NotFinished):
        proc.run_program(command, timeout_s=2)

    assert time.monotonic() - started < 5
    time.sleep(6)
    assert not marker.exists()


def test_private_folder_is_limited_to_its_owner(tmp_path, monkeypatch):
    folder = tmp_path / "state"
    if sys.platform != "win32":
        folder.mkdir(mode=0o755)
        make_private_dir(folder)
        assert stat.S_IMODE(folder.stat().st_mode) == 0o700
        return
    calls = []
    monkeypatch.setattr(
        proc, "run_program", lambda argv, **o: calls.append(argv) or proc.Done(1, "", "")
    )

    with pytest.raises(BackupError):
        make_private_dir(folder)

    assert "/inheritance:r" in calls[0] and calls[0][-1].endswith(":(OI)(CI)F")


@pytest.mark.skipif(sys.platform == "win32", reason="needs file modes")
def test_unreadable_repo_folder_is_an_error_not_an_empty_one(tmp_path):
    folder = tmp_path / "data" / "ab"
    folder.mkdir(parents=True)
    folder.chmod(0)
    try:
        with pytest.raises(OSError):
            scan_repo(tmp_path)
    finally:
        folder.chmod(0o700)
