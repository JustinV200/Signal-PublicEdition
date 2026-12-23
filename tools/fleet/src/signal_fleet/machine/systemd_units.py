"""Signal's switches on Linux: every `signal-*` user unit, service and timer.

Through `systemctl --user`, a small copy of setup's backend (its commands reach only its own
tools). The job run's service is never stopped or started: its timer is the switch.
"""

import os
import re
import shlex
from pathlib import Path

from signal_fleet.errors import FleetError
from signal_fleet.machine.also import turn_on_also
from signal_fleet.machine.switches import (
    JOB_NAMES,
    Run,
    autostart_rows,
    restore_list,
    was_on_from,
)
from signal_fleet.machine.windows_processes import DAEMON_MARKERS
from signal_fleet.move import WasOn
from signal_fleet.paths import FleetPaths
from signal_fleet.proc import run_program

SYSTEMCTL_TIMEOUT_S = 60
PATTERN = "signal-*"
SUFFIXES = (".service", ".timer")
ENABLED = ("enabled", "enabled-runtime")
STOPPED = ("inactive", "failed")
CONSOLE_PREFIX = "signal-console@"
SIGNAL_SERVICE = re.compile(r"/(signal-[^/]*\.service)(?:/|$)")


class SystemdSwitches:
    """The user's Signal units, through `run` (run_program, or a test's fake)."""

    def __init__(
        self, paths: FleetPaths, run: Run = run_program, proc_root: Path = Path("/proc")
    ) -> None:
        self._paths = paths
        self._run = run
        self._unit_dir = paths.home / ".config" / "systemd" / "user"
        self._proc = proc_root

    def what_is_on(self) -> WasOn:
        units = self._units()
        return was_on_from(
            [name for name, (file_state, _) in units.items() if file_state in ENABLED],
            [name for name, (_, active) in units.items() if active not in STOPPED],
            False,  # turning.py asks the port
            autostart_rows(self._paths, self._run),
        )

    def all_off(self) -> None:
        units = self._units()
        # The console first: it can start the others.
        for name in sorted(units, key=lambda n: (not n.startswith(CONSOLE_PREFIX), n)):
            file_state, active = units[name]
            if file_state in ENABLED:
                self._systemctl("disable", "--now", name)
            elif active not in STOPPED and name not in JOB_NAMES:
                self._systemctl("stop", name)

    def restore(
        self,
        was_on: WasOn,
        held: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
        old_name: str = "the old PC",
    ) -> list[str]:
        words = restore_list(self, self._paths, self._run, was_on, held)
        return words + turn_on_also(self, self._paths, self._run, also, held, old_name)

    def not_setups(self, known: set[str]) -> list[tuple[str, str]]:
        return [(name, self._program_of(name)) for name in self._units() if name not in known]

    def still_on(self) -> list[str]:
        return [
            f"the unit {name}"
            for name, (file_state, active) in self._units().items()
            if file_state in ENABLED or active not in STOPPED
        ]

    def ancestors_it_would_stop(self) -> list[str]:
        """Stopping a unit ends its whole cgroup; a shutdown ends a daemon's own children."""
        own = SIGNAL_SERVICE.search(self._read(self._proc / "self" / "cgroup").strip())
        found = [f"the unit {own.group(1)}"] if own else []
        pid, seen = os.getpid(), set()
        while pid > 1 and pid not in seen:
            seen.add(pid)
            words = self._read(self._proc / str(pid) / "cmdline").split("\0")
            line = " " + " ".join(word.rsplit("/", 1)[-1] for word in words) + " "
            if pid != os.getpid() and any(f" {marker} " in line for marker in DAEMON_MARKERS):
                found.append(f"PID {pid}")
            # "pid (name) state ppid ...": the name may hold spaces, so split after it.
            fields = self._read(self._proc / str(pid) / "stat").rpartition(")")[2].split()
            pid = int(fields[1]) if len(fields) > 1 else 0
        return found

    def exists(self, name: str) -> bool:
        return self._systemctl("show", "--property=LoadState", "--value", name) != "not-found"

    def is_running(self, name: str) -> bool:
        return self._systemctl("show", "--property=ActiveState", "--value", name) not in STOPPED

    def enable(self, name: str) -> None:
        self._systemctl("enable", name)

    def start(self, name: str) -> None:
        self._systemctl("start", name)

    def _units(self) -> dict[str, tuple[str, str]]:
        """Each Signal unit's (UnitFileState, ActiveState)."""
        names = set()
        for listing in (["list-unit-files"], ["list-units", "--all"]):
            out = self._systemctl(*listing, "--no-legend", "--plain", PATTERN)
            names |= {line.split()[0] for line in out.splitlines() if line.strip()}
        # An enabled template instance that isn't loaded exists only as a link.
        names |= {path.name for path in self._unit_dir.glob(f"*.wants/{PATTERN}")}
        wanted = sorted(n for n in names if n.endswith(SUFFIXES) and "@." not in n)
        if not wanted:
            return {}
        out = self._systemctl("show", "--property=UnitFileState,ActiveState", *wanted)
        states = [dict(line.split("=", 1) for line in b.splitlines()) for b in out.split("\n\n")]
        if len(states) != len(wanted):
            raise FleetError("systemctl didn't say how every Signal unit is")
        return {
            name: (state.get("UnitFileState", ""), state.get("ActiveState", ""))
            for name, state in zip(wanted, states, strict=True)
        }

    def _program_of(self, name: str) -> str:
        """The script or program a unit (or a timer's service) runs, without its arguments."""
        service = name.removesuffix(".timer") + ".service" if name.endswith(".timer") else name
        out = self._systemctl("show", "--property=ExecStart", "--value", service)
        argv = re.search(r"argv\[\]=(.*?) ;", out)
        if not argv:
            return ""
        words = shlex.split(argv.group(1))
        return next((w for w in words if w.endswith((".sh", ".py"))), words[0])

    def _systemctl(self, *args: str) -> str:
        done = self._run(["systemctl", "--user", *args], timeout_s=SYSTEMCTL_TIMEOUT_S)
        if done.code != 0:
            raise FleetError(f"systemctl {args[0]}: {done.err.strip()[-500:]}")
        return done.out.decode("utf-8", "replace").strip()

    @staticmethod
    def _read(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8", errors="replace")
        except OSError:  # it ended meanwhile
            return ""
