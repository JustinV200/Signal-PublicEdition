"""The proof sees what the switches don't, and the order around it."""

import os
import socket
import subprocess
import sys
from contextlib import contextmanager

import pytest
from support.fake_machine import FakePc, Task, make_paths

from signal_fleet.errors import Refused, StillRunning
from signal_fleet.machine import Machine, proof
from signal_fleet.machine.systemd_units import SystemdSwitches
from signal_fleet.machine.windows_tasks import WindowsSwitches

HOLD_THE_LOCK = """
import sys
from pathlib import Path
from signal_jsonstate import state_lock
with state_lock(Path(sys.argv[1])):
    print("held", flush=True)
    sys.stdin.read()
"""


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds * 30  # one more look, then the limit is up


@contextmanager
def other_process_holding(lock_path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    child = subprocess.Popen(
        [sys.executable, "-c", HOLD_THE_LOCK, str(lock_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        assert child.stdout.readline().strip() == b"held"
        yield
    finally:
        child.communicate(timeout=30)  # closing its stdin ends it


def proof_over(pc, ports=()):
    clock = Clock()
    switches = WindowsSwitches(pc.paths, pc.run)
    return proof.Proof(pc.paths, switches, ports, clock.sleep, clock)


def test_running_sessions_daemon_is_seen(tmp_path):
    pc = FakePc(make_paths(tmp_path))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        port = listener.getsockname()[1]
        with pytest.raises(StillRunning, match=str(port)):
            proof_over(pc, (port,)).__enter__()


def test_a_daemon_started_by_hand_is_seen(tmp_path):
    pc = FakePc(make_paths(tmp_path, "rooms", "scheduler"))
    (pc.paths.repo_root / "tools" / "scheduler" / ".state").mkdir()
    rooms = proof.lock_path(pc.paths, "rooms")
    with other_process_holding(rooms):
        with pytest.raises(StillRunning, match="rooms daemon"):
            proof_over(pc).__enter__()
        # What was taken on the way is let go again.
        assert not proof.is_held(proof.lock_path(pc.paths, "scheduler"))
    with proof_over(pc) as held:
        assert proof.is_held(rooms)
        with held:  # a second turn-off in one run keeps them
            assert proof.is_held(rooms)
    assert not proof.is_held(rooms)
    assert not proof.lock_path(pc.paths, "rcs").parent.exists()  # skipped, not made


def test_turn_off_shuts_sessions_down_around_the_switches(tmp_path):
    pc = FakePc(make_paths(tmp_path, "sessions", "rooms"))
    pc.tasks["Signal rooms daemon"] = Task("rooms")
    (pc.paths.rooms_state).mkdir(parents=True)
    machine = Machine(
        pc.paths, job_limit_s=0, switches=WindowsSwitches(pc.paths, pc.run), run=pc.run, ports=()
    )
    was_on = machine.what_is_on()

    machine.turn_off()
    machine.turn_off()
    assert pc.calls[0] == pc.calls[2] == "sessions shutdown"
    assert proof.is_held(proof.lock_path(pc.paths, "rooms"))
    machine.turn_on(was_on)

    assert not proof.is_held(proof.lock_path(pc.paths, "rooms"))
    assert pc.on() == {"Signal rooms daemon"}


def windows_ancestors(pc, parent_exe, parent_command):
    pc.add_process(2, 1, parent_exe, parent_command)
    pc.add_process(3, 2, "C:\\bin\\pwsh.exe", "pwsh.exe")
    pc.processes.append(
        {"pid": os.getpid(), "parent": 3, "exe": "x", "command": "fleet", "created": 9}
    )
    return WindowsSwitches(pc.paths, pc.run)


def linux_ancestors(pc, tmp_path, cgroup, parent_command):
    root = tmp_path / "proc"
    for pid, parent, command in (
        (os.getpid(), 3, "fleet"),
        (3, 2, "bash"),
        (2, 1, parent_command),
    ):
        folder = root / str(pid)
        folder.mkdir(parents=True)
        (folder / "stat").write_text(f"{pid} (a b) S {parent} 0 0")
        (folder / "cmdline").write_text(command.replace(" ", "\0"))
    (root / "self").mkdir()
    (root / "self" / "cgroup").write_text(cgroup)
    return SystemdSwitches(pc.paths, pc.run, root)


@pytest.mark.parametrize(
    "case, stops",
    [
        ("windows task", True),
        ("windows sessions daemon", True),
        ("windows desktop", False),
        ("linux unit", True),
        ("linux sessions daemon", True),
        ("linux desktop", False),
    ],
)
def test_refuses_from_a_terminal_it_would_end(tmp_path, case, stops):
    pc = FakePc(make_paths(tmp_path))
    pc.tasks["Signal console (x, port 1)"] = Task("console", arguments="-m signal_console serve")
    app = "0::/user.slice/user@1000.service/app.slice"
    if case.startswith("windows"):
        parent = {
            "windows task": ("C:\\bin\\uvw.exe", "uvw.exe -m signal_console serve"),
            "windows sessions daemon": ("C:\\py\\python.exe", '"C:\\s\\sessions.exe" serve'),
            "windows desktop": ("C:\\Windows\\explorer.exe", "explorer.exe"),
        }[case]
        switches = windows_ancestors(pc, *parent)
    else:
        unit = "signal-console@8790.service" if case == "linux unit" else "term.scope"
        daemon = "python -m claude_sessions serve" if "daemon" in case else "kitty"
        switches = linux_ancestors(pc, tmp_path, f"{app}/{unit}", daemon)
    machine = Machine(pc.paths, job_limit_s=0, switches=switches, run=pc.run, ports=())

    if not stops:
        machine.refuse_own_terminal()
        return
    with pytest.raises(Refused, match="Start menu"):
        machine.turn_off()
    assert pc.calls == []
