"""The CLI and MCP start the installed unit of this checkout, never a second daemon."""

import subprocess

import pytest

from claude_sessions.config import REPO_ROOT, Settings
from claude_sessions.ipc import launcher, unit_start

HERE = str(REPO_ROOT)
OTHER_PORT = 18766


def _shown(workdir="", project="tools/sessions"):
    exec_start = f"{{ argv[]=/usr/bin/uv run --project {project} ; }}"
    return f"WorkingDirectory={workdir}\nExecStart={exec_start}\n"


@pytest.mark.parametrize(
    ("shown", "port", "fails", "outcome"),
    [
        (_shown(HERE), None, "", "unit"),
        (_shown(project=f"{HERE}/tools/sessions"), None, "", "unit"),
        ("WorkingDirectory=\nExecStart=\n", None, "", "spawn"),  # not installed
        (_shown(f"{HERE}-old", f"{HERE}-old/tools/sessions"), None, "", "spawn"),
        (_shown(HERE), OTHER_PORT, "", "spawn"),
        (_shown(HERE), None, "start", "error"),
        (_shown(HERE), None, "show", "error"),
    ],
)
def test_only_this_checkouts_unit_is_started_instead_of_a_second_daemon(
    monkeypatch, tmp_path, shown, port, fails, outcome
):
    calls, spawned = [], []

    def run(argv, **_):
        calls.append(argv[2])
        return subprocess.CompletedProcess(argv, int(argv[2] == fails), shown, "")

    (tmp_path / unit_start.UNIT).touch()
    monkeypatch.setattr(unit_start.sys, "platform", "linux")
    monkeypatch.setattr(unit_start, "UNIT_DIR", tmp_path)
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(launcher, "_popen", lambda command, *_: spawned.append(command))
    settings = Settings(state_dir=tmp_path, **({"daemon_port": port} if port else {}))

    if outcome == "error":
        with pytest.raises(OSError):
            launcher.spawn_daemon(settings)
    else:
        launcher.spawn_daemon(settings)

    if outcome != "error":
        assert ("start" in calls) is (outcome == "unit")
    assert len(spawned) == (1 if outcome == "spawn" else 0)
