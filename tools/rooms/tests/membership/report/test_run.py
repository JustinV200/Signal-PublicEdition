"""The command runner: hung process trees, its working folder, tools that aren't installed."""

import sys
import time
from pathlib import Path

from signal_rooms.membership.report.collect import run

_HANG = "import time; time.sleep(90)"
# The child starts a grandchild that inherits its stdout, then both hang.
_TREE = f"import subprocess, sys; subprocess.Popen([sys.executable, '-c', {_HANG!r}]); {_HANG}"


def test_a_hung_grandchild_is_killed_too(monkeypatch):
    monkeypatch.setattr(run, "_FINAL_WAIT_S", 60.0)  # so only a killed tree returns in time
    began = time.monotonic()
    assert run.run_text([sys.executable, "-c", _TREE], 3.0) is None
    assert time.monotonic() - began < 30


def test_a_command_starts_in_the_repo_not_the_current_folder(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    cwd = run.run_text([sys.executable, "-c", "import os; print(os.getcwd())"], 30.0)
    assert Path(cwd.strip()).resolve() == run.REPO_ROOT.resolve()


def test_an_unsynced_tool_has_no_command(monkeypatch, tmp_path):
    monkeypatch.setattr(run, "REPO_ROOT", tmp_path)
    assert run.tool_command("usage", "check") is None
