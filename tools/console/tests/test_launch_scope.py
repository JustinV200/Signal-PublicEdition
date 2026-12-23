"""spawn_detached under a systemd user service: the child gets a scope of its own."""

import os
import sys
import time

import pytest

from signal_console.launch import spawn_detached

# A stand-in systemd-run: logs its arguments, then execs what follows `--`, as --scope does.
# BROKEN makes it fail as it does with no user bus.
FAKE_SYSTEMD_RUN = """#!/bin/sh
echo "$*" >> "$CALLS"
[ -z "$BROKEN" ] || exit 1
while [ "$1" != -- ]; do shift; done
shift
exec "$@"
"""


@pytest.fixture
def systemd_run(monkeypatch, tmp_path):
    """The stand-in first on PATH; returns the file its arguments are logged to."""
    fake = tmp_path / "systemd-run"
    fake.write_text(FAKE_SYSTEMD_RUN, encoding="utf-8")
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.setenv("CALLS", str(tmp_path / "calls"))
    monkeypatch.delenv("BROKEN", raising=False)
    return tmp_path / "calls"


@pytest.mark.skipif(sys.platform == "win32", reason="systemd is Linux's")
@pytest.mark.parametrize(("under_service", "broken"), [(False, ""), (True, "1")])
def test_a_child_that_needs_a_scope_is_not_started_without_one(
    monkeypatch, tmp_path, systemd_run, under_service, broken
):
    monkeypatch.setenv("INVOCATION_ID", "0123" if under_service else "")
    monkeypatch.setenv("BROKEN", broken)
    command = ["/bin/sh", "-c", "touch ran"]

    with (tmp_path / "out").open("wb") as log_file, pytest.raises(OSError):
        spawn_detached(command, tmp_path, log_file, os.environ, require_scope=True)

    time.sleep(0.2)
    assert not (tmp_path / "ran").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="systemd is Linux's")
@pytest.mark.parametrize(
    ("under_service", "broken", "is_scoped"),
    [(True, "", True), (False, "", False), (True, "1", False)],
)
def test_a_child_of_a_service_starts_in_its_own_scope(
    monkeypatch, tmp_path, caplog, systemd_run, under_service, broken, is_scoped
):
    calls, output = systemd_run, tmp_path / "out"
    monkeypatch.setenv("BROKEN", broken)
    if under_service:
        monkeypatch.setenv("INVOCATION_ID", "0123")
    else:
        monkeypatch.delenv("INVOCATION_ID", raising=False)

    with output.open("wb") as log_file:
        process = spawn_detached(["/bin/sh", "-c", "echo $$"], tmp_path, log_file, os.environ)
    assert process.wait(timeout=10) == 0

    # The command ran either way, and its pid is its own, which the hub's record relies on.
    assert output.read_text(encoding="utf-8").strip() == str(process.pid)
    logged = calls.read_text(encoding="utf-8") if calls.exists() else ""
    assert ("--user --scope --quiet --collect -- /bin/sh" in logged) is is_scoped
    assert len(caplog.records) == (1 if broken else 0)
