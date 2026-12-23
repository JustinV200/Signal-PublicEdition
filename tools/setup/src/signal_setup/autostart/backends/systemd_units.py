"""systemd user units through `systemctl --user`: the Linux backend of the Scheduler protocol.

Lists the Signal units (`signal-*` files in ~/.config/systemd/user/, plus instances of a
template such as signal-console@8790.service that are enabled), and enables, disables,
starts, stops, removes and re-times them. A service with a timer is managed as the timer:
enabled means the timer is, running means its service is. Each call runs one command
through the `run` function a SystemdScheduler is given, so tests pass a fake.
"""

import getpass
import json
import os
import subprocess
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from signal_setup.autostart.backends.unit_files import DEFAULT_UNIT_DIR, UnitSpec, write_units
from signal_setup.autostart.scheduler import AutostartRefused, TaskState
from signal_setup.autostart.when import when_from_timer_file

SYSTEMCTL_TIMEOUT_S = 60
UNIT_PREFIX = "signal-"
SUFFIXES = (".service", ".timer")
# Where systemd keeps when each Persistent timer last ran.
DEFAULT_STAMP_DIR = Path.home() / ".local" / "share" / "systemd" / "timers"
LIVE_STATES = ("active", "activating")

LINGER_FIX = "Run `loginctl enable-linger` so Signal starts at boot and survives logout."

RunCommand = Callable[[Sequence[str]], str]


def run_command(argv: Sequence[str]) -> str:
    """Run `argv` and return its stdout.

    Raises:
        RuntimeError: the program is missing, timed out, or exited non-zero (its stderr,
            or the exit code, as the message).
    """
    try:
        result = subprocess.run(
            list(argv), capture_output=True, text=True, timeout=SYSTEMCTL_TIMEOUT_S
        )
    except FileNotFoundError as error:
        raise RuntimeError(f"{argv[0]} isn't installed or isn't on PATH") from error
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"{argv[0]} took over {SYSTEMCTL_TIMEOUT_S} s") from error
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"{argv[0]} exited {result.returncode}")
    return result.stdout


def _paired_service(name: str) -> str:
    """The service a timer starts (a service is its own)."""
    return name[: -len(".timer")] + ".service" if name.endswith(".timer") else name


class SystemdScheduler:
    """The user's Signal units, through `run` (run_command, or a test's fake)."""

    def __init__(
        self,
        run: RunCommand = run_command,
        unit_dir: Path = DEFAULT_UNIT_DIR,
        stamp_dir: Path = DEFAULT_STAMP_DIR,
    ) -> None:
        self._run = run
        self._unit_dir = unit_dir
        self._stamp_dir = stamp_dir

    def _systemctl(self, *args: str) -> str:
        """Run `systemctl --user <args>`."""
        return self._run(["systemctl", "--user", *args])

    def _show(self, name: str, prop: str) -> str:
        """One property of a unit (a missing unit reads as its default)."""
        return self._systemctl("show", f"--property={prop}", "--value", name).strip()

    def _names(self) -> list[str]:
        """Names of the Signal units to manage, with the service of a timer left out."""
        # A template's enabled instances exist only as links in a *.wants folder.
        found = {p.name for p in self._unit_dir.glob(f"{UNIT_PREFIX}*")}
        found |= {p.name for p in self._unit_dir.glob(f"*.wants/{UNIT_PREFIX}*")}
        names = {n for n in found if n.endswith(SUFFIXES) and "@." not in n}
        return sorted(n for n in names if n.endswith(".timer") or _paired_timer(n) not in names)

    def _timer_times(self) -> dict[str, tuple[str | None, str | None]]:
        """Each timer's (next, last) run as ISO 8601 with the local offset, from
        `list-timers --output=json` (`next` and `last` are microseconds since the epoch;
        0 or missing means none)."""
        try:
            listed = json.loads(self._systemctl("list-timers", "--all", "--output=json") or "[]")
        except (RuntimeError, ValueError):
            # An old systemd has no JSON output; these are extras, so rows go without.
            return {}
        return {row["unit"]: (_iso(row.get("next")), _iso(row.get("last"))) for row in listed}

    def _last_result(self, name: str, last_run: str | None, running: bool) -> str | None:
        """How the unit's service last ended: "ok", "failed", or None if it never ran or is
        running now (its Result is still the previous run's)."""
        if last_run is None or running:
            return None
        result = self._show(_paired_service(name), "Result")
        if not result:
            return None
        return "ok" if result == "success" else "failed"

    def states(self) -> dict[str, TaskState]:
        """Each Signal unit's name, state, next run and last run."""
        times = self._timer_times()
        states = {}
        for name in self._names():
            next_run, last_run = times.get(name, (None, None))
            running = self._show(_paired_service(name), "ActiveState") in LIVE_STATES
            states[name] = TaskState(
                enabled=self._show(name, "UnitFileState") == "enabled",
                running=running,
                next_run=next_run,
                last_run=last_run,
                last_result=self._last_result(name, last_run, running),
                when=when_from_timer_file(self._timer_text(name)),
            )
        return states

    def _timer_path(self, name: str) -> Path:
        """The .timer file that goes with unit `name` (a service's, or the timer itself)."""
        return self._unit_dir / (_base(name) + ".timer")

    def _timer_text(self, name: str) -> str | None:
        """The unit's .timer file text, or None when it has none (a plain service)."""
        path = self._timer_path(name)
        return path.read_text(encoding="utf-8") if path.is_file() else None

    def enable(self, name: str) -> None:
        """Link the unit into signal.target. A timer also starts now (a timer that isn't
        started waits for the next login); a service isn't started."""
        self._systemctl("enable", *(("--now",) if name.endswith(".timer") else ()), name)

    def disable(self, name: str) -> None:
        """Unlink the unit. A timer also stops now; a running service keeps running."""
        self._systemctl("disable", *(("--now",) if name.endswith(".timer") else ()), name)

    def start(self, name: str) -> None:
        """Run the job now: the service itself, or a timer's service."""
        self._systemctl("start", _paired_service(name))

    def stop(self, name: str) -> None:
        """Stop the unit, and a timer's service too."""
        self._systemctl("stop", name)
        if name.endswith(".timer"):
            self._systemctl("stop", _paired_service(name))

    def remove(self, name: str) -> None:
        """Disable the unit and delete its .timer and .service files (a running process keeps
        running), then reload systemd. A template instance can't be removed here.

        Raises:
            AutostartRefused: `name` is a template instance.
        """
        if "@" in name:
            raise AutostartRefused(f"{name} is a template instance, so it can't be removed here")
        self.disable(name)
        for suffix in SUFFIXES:
            (self._unit_dir / (_base(name) + suffix)).unlink(missing_ok=True)
        self._systemctl("daemon-reload")

    def _rewrite_timer(self, name: str, edit: Callable[[list[str]], list[str]]) -> None:
        """Replace the timer file's lines with `edit(lines)`, atomically, reload systemd and
        start the timer again if it's enabled (so the new time takes hold).

        A new time that just passed must not run the job: the timer is stopped before the
        reload (reloading a running one fires it at once) and marked as just run before the
        start (systemd would otherwise make the run up). An interval job may run once at once
        when its timer wasn't active, and touching the stamp shows up as a last run.

        Raises:
            AutostartRefused: the unit has no timer.
        """
        path = self._timer_path(name)
        if not path.is_file():
            raise AutostartRefused(f"{name} has no timer, so it has no time to change")
        lines = edit(path.read_text(encoding="utf-8").splitlines())
        enabled = self._show(path.name, "UnitFileState") == "enabled"
        if self._show(path.name, "ActiveState") in LIVE_STATES:
            self._systemctl("stop", path.name)
        try:
            temp = path.with_suffix(".timer.tmp")
            temp.write_text("\n".join(lines) + "\n", encoding="utf-8")
            os.replace(temp, path)
            self._systemctl("daemon-reload")
        finally:  # a failed write or reload must not leave the timer stopped
            self._stamp_dir.mkdir(parents=True, exist_ok=True)
            (self._stamp_dir / f"stamp-{path.name}").touch()
            if enabled:
                self._systemctl("start", path.name)

    def command_lines(self) -> list[str]:
        """No process list on Linux."""
        # shortcut: hand-started daemons aren't detected on Linux; read /proc/*/cmdline
        # if that's ever needed.
        return []

    def set_interval(self, name: str, minutes: int) -> None:
        """Rewrite the timer's OnUnitActiveSec line to `minutes`."""
        self._rewrite_timer(
            name,
            lambda lines: [
                f"OnUnitActiveSec={minutes}min" if _key(line) == "OnUnitActiveSec" else line
                for line in lines
            ],
        )

    def set_daily(self, name: str, times: list[str]) -> None:
        """Replace the timer's OnCalendar lines with one per "HH:MM"."""
        calendar = [f"OnCalendar=*-*-* {t}:00" for t in times]

        def edit(lines: list[str]) -> list[str]:
            first = next((i for i, x in enumerate(lines) if _key(x) == "OnCalendar"), None)
            kept = [x for x in lines if _key(x) != "OnCalendar"]
            return kept if first is None else kept[:first] + calendar + kept[first:]

        self._rewrite_timer(name, edit)

    def install(self, spec: UnitSpec) -> str:
        """Write `spec`'s unit files, reload systemd and enable signal.target (not started).

        Returns "" when lingering is on, else a line telling the owner to enable it.
        """
        write_units(spec, self._unit_dir)
        self._systemctl("daemon-reload")
        self._systemctl("enable", "signal.target")
        return "" if self.linger_enabled() else LINGER_FIX

    def linger_enabled(self) -> bool:
        """True when user services keep running without a login session.

        Without it, units stop at logout and don't start at boot; the fix is
        `loginctl enable-linger`.
        """
        try:
            out = self._run(["loginctl", "show-user", getpass.getuser(), "--property=Linger"])
        except RuntimeError:  # loginctl fails with no login session: not lingering
            return False
        return out.strip() == "Linger=yes"


def _key(line: str) -> str:
    """The setting name of a unit file line ("OnCalendar" for "OnCalendar=..."), as the
    reader in when.py takes it."""
    return line.partition("=")[0].strip()


def _base(name: str) -> str:
    """A unit name without its .service or .timer suffix."""
    return name.removesuffix(".timer").removesuffix(".service")


def _paired_timer(service: str) -> str:
    """The timer that would start `service`."""
    return service[: -len(".service")] + ".timer"


def _iso(epoch_us: int | None) -> str | None:
    """Microseconds since the epoch as ISO 8601 with the local offset; None for 0 or missing."""
    if not epoch_us:
        return None
    return datetime.fromtimestamp(epoch_us / 1e6).astimezone().isoformat(timespec="seconds")
