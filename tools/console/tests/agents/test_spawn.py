"""spawn_daemon on Linux: this checkout's systemd unit is started instead of a second daemon."""

import sys

import pytest

from signal_console import systemd_unit
from signal_console.agents import spawn
from signal_console.paths import REPO_ROOT

# A stand-in systemctl: logs its arguments and shows the unit WORKDIR and EXEC describe.
# FAILS names the command that fails (show, start).
FAKE_SYSTEMCTL = """#!/bin/sh
echo "$*" >> "$CALLS"
if [ "$2" = "$FAILS" ]; then exit 1; fi
if [ "$2" = show ]; then
  echo "WorkingDirectory=$WORKDIR"
  echo "ExecStart=$EXEC"
fi
"""
PORT = spawn.DEFAULT_DAEMON_PORT
OTHER_PORT = 18766
HERE = str(REPO_ROOT)


def _exec(project):
    return f"{{ path=/usr/bin/uv ; argv[]=/usr/bin/uv run --project {project} ; }}"


EXEC_HERE = _exec(f"{HERE}/tools/sessions")
EXEC_RELATIVE = _exec("tools/sessions")
EXEC_SIBLING = _exec(f"{HERE}-old/tools/sessions")


@pytest.mark.skipif(sys.platform == "win32", reason="systemd is Linux's")
@pytest.mark.parametrize(
    ("workdir", "exec_start", "port", "fails", "outcome"),
    [
        (HERE, EXEC_RELATIVE, PORT, "", "unit"),
        ("", EXEC_HERE, PORT, "", "unit"),
        ("", "", PORT, "", "spawn"),  # not installed
        ("/elsewhere/Signal", EXEC_RELATIVE, PORT, "", "spawn"),
        (f"{HERE}-old", EXEC_SIBLING, PORT, "", "spawn"),  # a sibling sharing the prefix
        (HERE, EXEC_RELATIVE, OTHER_PORT, "", "spawn"),  # the unit serves the default port only
        (HERE, EXEC_RELATIVE, PORT, "start", "error"),  # refused: no second daemon
        (HERE, EXEC_RELATIVE, PORT, "show", "error"),  # installed, but can't be asked
    ],
)
def test_only_this_checkouts_unit_is_started_instead_of_a_second_daemon(
    monkeypatch, tmp_path, workdir, exec_start, port, fails, outcome
):
    calls, spawned = tmp_path / "calls", []
    fake = tmp_path / "systemctl"
    fake.write_text(FAKE_SYSTEMCTL, encoding="utf-8")
    fake.chmod(0o755)
    (tmp_path / spawn.SESSIONS_UNIT).touch()
    for name, value in (("CALLS", calls), ("WORKDIR", workdir), ("EXEC", exec_start)):
        monkeypatch.setenv(name, str(value))
    monkeypatch.setenv("FAILS", fails)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setattr(systemd_unit, "UNIT_DIR", tmp_path)
    monkeypatch.setattr(spawn.shutil, "which", lambda name: str(tmp_path / name))
    monkeypatch.setattr(spawn, "SESSIONS_STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(spawn, "spawn_detached", lambda command, *_: spawned.append(command))

    if outcome == "error":
        with pytest.raises(OSError):
            spawn.spawn_daemon(port)
    else:
        spawn.spawn_daemon(port)

    log = calls.read_text(encoding="utf-8") if calls.exists() else ""
    if outcome != "error":
        assert (f"--user start --no-block {spawn.SESSIONS_UNIT}" in log) is (outcome == "unit")
    assert len(spawned) == (1 if outcome == "spawn" else 0)
