"""Programs are started from absolute PATH entries only, never from the current folder."""

import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from signal_rooms import owner_only, sessions_cli
from signal_rooms.code.ask import sessions_call
from signal_rooms.code.ask.model import AskError
from signal_rooms.code.git.blobs import read_blobs
from signal_rooms.code.git.runner import GitError, run_git
from signal_rooms.events.brief.sender import run_brief_cli


def _read_a_blob() -> None:
    with tempfile.TemporaryFile() as out:
        read_blobs(Path.cwd(), ["0" * 40], out)


# Every start that takes its program from PATH: (program, the call, what it raises when it fails).
SITES = [
    pytest.param("git", lambda: run_git(Path.cwd(), ["status"]), GitError, id="git"),
    pytest.param("git", _read_a_blob, GitError, id="blobs"),
    pytest.param("uv", lambda: sessions_call.start_request({}), AskError, id="ask"),
    pytest.param(
        "uv", sessions_cli.SessionsCli(False).tools, sessions_cli.SessionsError, id="sessions"
    ),
    pytest.param("uv", lambda: run_brief_cli([]), OSError, id="brief"),
]


def _plant(folder: Path, *names: str) -> None:
    folder.mkdir(exist_ok=True)
    for name in names:
        for suffix in (".exe", ".bat", ""):
            (folder / f"{name}{suffix}").write_text("exit 0", encoding="utf-8")
            (folder / f"{name}{suffix}").chmod(0o755)


@pytest.fixture
def started(monkeypatch, tmp_path):
    """Run in a folder full of planted programs; return the argv of every attempted start."""
    _plant(tmp_path / "room", "git", "uv", "icacls")
    monkeypatch.chdir(tmp_path / "room")
    # Agent shells set this, which would hide Windows searching the current folder.
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        raise OSError("not really started")

    monkeypatch.setattr(subprocess, "run", run)
    return commands


@pytest.mark.parametrize(("name", "call", "error"), SITES)
def test_the_program_comes_from_an_absolute_path_entry(
    started, monkeypatch, tmp_path, name, call, error
):
    _plant(tmp_path / "bin", name)
    monkeypatch.setenv("PATH", os.pathsep.join((".", "", str(tmp_path / "bin"))))
    with pytest.raises((error, OSError)):
        call()
    assert Path(started[0][0]).parent == tmp_path / "bin"


@pytest.mark.parametrize(("name", "call", "error"), SITES)
def test_a_program_only_in_the_current_folder_is_missing(started, monkeypatch, name, call, error):
    monkeypatch.setenv("PATH", os.pathsep.join((".", "")))
    with pytest.raises(error):
        call()
    assert started == []


@pytest.mark.skipif(os.name != "nt", reason="only Windows runs icacls")
def test_icacls_is_windows_own(started, tmp_path):
    with pytest.raises(OSError):
        owner_only.restrict_to_owner(tmp_path / "file")
    program = Path(started[0][0])
    assert program.is_absolute() and program.parent.name == "System32"
