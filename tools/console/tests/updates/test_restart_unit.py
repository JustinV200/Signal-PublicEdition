"""An update restart under systemd: the console's own unit is restarted, never another's.

And never a second console, or none: when we can't tell or can't do it safely, the old
server stays.
"""

import os
import signal
import subprocess

import pytest

from signal_console.updates.restart import helper, spawn

UNIT = "signal-console@8790.service"
SLICE = "0::/user.slice/user-1000.slice/user@1000.service/app.slice/"
UNSURE = OSError  # own_unit couldn't tell


@pytest.mark.parametrize(
    ("leaf", "invocation", "shown", "unit"),
    [
        (UNIT, "0123", (0, f"MainPID={os.getpid()}"), UNIT),
        (UNIT, "0123", (0, f"MainPID={os.getppid()}"), UNIT),  # `uv run` is the main process
        (UNIT, "", (0, f"MainPID={os.getpid()}"), None),
        ("run-p1-i2.scope", "0123", (0, f"MainPID={os.getpid()}"), None),
        ("tmux.service", "0123", (0, "MainPID=1"), None),  # inside some other service
        (UNIT, "0123", (1, ""), UNSURE),
        (UNIT, "0123", (0, "MainPID=0"), UNSURE),
        (UNIT, "0123", None, UNSURE),  # systemctl hung
    ],
)
def test_own_unit_names_only_the_service_this_server_runs_as(
    monkeypatch, tmp_path, leaf, invocation, shown, unit
):
    cgroup = tmp_path / "cgroup"
    cgroup.write_text(f"{SLICE}{leaf}\n", encoding="utf-8")
    monkeypatch.setattr(spawn.sys, "platform", "linux")
    monkeypatch.setattr(spawn, "CGROUP_FILE", cgroup)
    monkeypatch.setenv("INVOCATION_ID", invocation)
    monkeypatch.setattr(subprocess, "run", _systemctl([], show=shown))

    if unit is UNSURE:
        with pytest.raises(OSError):
            spawn.own_unit()
    else:
        assert spawn.own_unit() == unit


class FakeHelper:
    """The helper's Popen, still running."""

    pid = 4242
    killed = False

    def poll(self):
        return None

    def kill(self):
        self.killed = True


class FakeLoop:
    def __init__(self):
        self.calls = []

    def call_later(self, delay, *call):
        self.calls.append(call)


@pytest.mark.parametrize(
    ("unit", "helper_left", "stops"),
    [(UNIT, True, True), (UNIT, False, False), (None, False, True)],
)
def test_the_server_stops_only_once_the_helper_can_outlive_it(
    monkeypatch, tmp_path, unit, helper_left, stops
):
    helper_process, loop, spawned = FakeHelper(), FakeLoop(), []
    for pid, leaf in (("self", UNIT), (helper_process.pid, "run-1.scope" if helper_left else UNIT)):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "cgroup").write_text(f"{SLICE}{leaf}\n", encoding="utf-8")

    def fake_spawn(command, cwd, log_file, env, **options):
        spawned.append((command, options))
        return helper_process

    monkeypatch.setattr(spawn, "CGROUP_FILE", tmp_path / "self" / "cgroup")
    monkeypatch.setattr(spawn, "SCOPE_WAIT_S", 0.05)
    monkeypatch.setattr(spawn, "own_unit", lambda: unit)
    monkeypatch.setattr(spawn, "spawn_detached", fake_spawn)
    restarter = spawn.ConsoleRestarter(8790, tmp_path, loop)
    restarter(False)

    if stops:
        restarter.start_pending()
    else:
        with pytest.raises(OSError):
            restarter.start_pending()

    command, options = spawned[0]
    assert (f"--unit={UNIT}" in command) is bool(unit)
    assert options == {"require_scope": bool(unit)}
    assert helper_process.killed is not stops
    assert loop.calls == ([(signal.raise_signal, signal.SIGINT)] if stops else [])


WITH_UNIT = [f"--unit={UNIT}"]


@pytest.mark.parametrize(
    ("extra", "restart", "port_free", "starts_a_server"),
    [
        (WITH_UNIT, 0, True, False),
        ([*WITH_UNIT, "--sync"], 0, True, False),
        ([], 0, True, True),
        (WITH_UNIT, 1, True, True),  # refused
        (WITH_UNIT, 1, False, False),  # something already serves the port
        (WITH_UNIT, None, True, True),  # systemctl hung
        (WITH_UNIT, None, False, False),
    ],
)
def test_the_helper_restarts_the_unit_and_never_starts_a_second_server(
    monkeypatch, tmp_path, extra, restart, port_free, starts_a_server
):
    calls, started, synced = [], [], []
    monkeypatch.setattr(helper, "_wait_for_port_free", lambda port: True)
    monkeypatch.setattr(helper, "_is_port_free", lambda port: port_free)
    monkeypatch.setattr(helper, "_sync_console", lambda: synced.append(list(calls)))
    monkeypatch.setattr(helper.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(helper, "STATE_DIR", tmp_path)
    monkeypatch.setattr(helper, "spawn_detached", lambda command, *_: started.append(command))
    monkeypatch.setattr(subprocess, "run", _systemctl(calls, restart=restart))

    assert helper.main(["--port", "18790", *extra]) == 0

    assert bool(started) is starts_a_server
    assert synced == ([[]] if "--sync" in extra else [])  # before systemd is asked
    asked = [["systemctl", "--user", "restart", "--no-block", UNIT]]
    assert calls == (asked if f"--unit={UNIT}" in extra else [])


def _systemctl(calls, restart=0, show=None):
    """A fake subprocess.run: `restart` is its exit code and `show` (code, output).

    None in either place means that call hangs.
    """

    def run(argv, **_):
        calls.append(argv)
        answer = show if "show" in argv else None if restart is None else (restart, "")
        if answer is None:
            raise subprocess.TimeoutExpired(argv, 10)
        return subprocess.CompletedProcess(argv, answer[0], answer[1], "")

    return run
