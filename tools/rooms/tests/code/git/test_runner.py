"""run_git never runs a repo's own hooks."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from signal_rooms.code.git import GitError, read_blobs, run_git

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="needs git")


def test_hooks_never_run(tmp_path):
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    hooks, marker = tmp_path / "hooks", tmp_path / "ran"
    hooks.mkdir()
    (hooks / "pre-commit").write_text(f"#!/bin/sh\ntouch '{marker.as_posix()}'\n")
    subprocess.run(["git", "-C", str(repo), "config", "core.hooksPath", str(hooks)], check=True)
    identity = ["-c", "user.name=t", "-c", "user.email=t@t"]
    run_git(repo, [*identity, "commit", "--allow-empty", "-m", "x"])
    assert not marker.exists()


def test_inherited_git_env_ignored(tmp_path, monkeypatch):
    repo = tmp_path / "r"
    repo.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "bogus"))
    assert Path(run_git(repo, ["rev-parse", "--show-toplevel"])).resolve() == repo.resolve()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows consoles")
def test_git_calls_open_no_window(tmp_path, monkeypatch):
    """The daemon has no console (pythonw), so a git call without the flag opens a window."""
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    real, flags = subprocess.run, []

    def spy(*args, **kwargs):
        flags.append(kwargs.get("creationflags", 0))
        return real(*args, **kwargs)

    monkeypatch.setattr(subprocess, "run", spy)
    run_git(tmp_path, ["status"])
    with (tmp_path / "out").open("wb") as out:
        read_blobs(tmp_path, [], out)
    assert flags and all(flag & subprocess.CREATE_NO_WINDOW for flag in flags)


def test_failure_is_words(tmp_path):
    with pytest.raises(GitError):
        run_git(tmp_path, ["rev-parse", "--verify", "nope"])
