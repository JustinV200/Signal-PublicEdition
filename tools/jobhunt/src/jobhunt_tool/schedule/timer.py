"""The systemd user timer for runs (Linux): the same functions task.py has for Windows."""

import os
import re
from pathlib import Path

from jobhunt_tool.schedule.task import Runner, TaskError, run_program
from jobhunt_tool.settings import DAYS

TIMER = "signal-jobhunt.timer"
SERVICE = "signal-jobhunt.service"
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
# Where systemd keeps when each Persistent timer last ran.
STAMP_DIR = Path.home() / ".local" / "share" / "systemd" / "timers"

_TIMEOUT_S = 30.0
# "*-*-* 09:00:00", with "Mon,Wed " in front for some days only.
_CALENDAR = re.compile(r"^(?:([A-Z][a-z]{2}(?:,[A-Z][a-z]{2})*) )?\*-\*-\* (\d{2}:\d{2}):00$")
_RUNNING_STATES = ("active", "activating", "reloading", "deactivating")


def _systemctl(runner: Runner, *args: str) -> tuple[int, str, str]:
    return runner(["systemctl", "--user", *args], _TIMEOUT_S)


def _checked(runner: Runner, *args: str) -> None:
    code, _, err = _systemctl(runner, *args)
    if code != 0:
        raise TaskError(err.strip() or f"systemctl {args[0]} exited {code}")


def read_task_state(runner: Runner = run_program) -> str:
    """'on' (enabled), 'off', 'missing' or 'unknown'. Never raises."""
    code, out, _ = _systemctl(runner, "show", TIMER, "-p", "LoadState,UnitFileState")
    if code != 0:
        return "unknown"
    shown = dict(line.partition("=")[::2] for line in out.splitlines())
    if shown.get("LoadState") == "not-found":
        return "missing"
    return "on" if shown.get("UnitFileState") == "enabled" else "off"


def read_task_times(runner: Runner = run_program) -> list[str] | None:
    """The timer file's run times as sorted, distinct HH:MM, or None (see read_task_slots)."""
    slots = read_task_slots(runner)
    return None if slots is None else sorted(slots)


def read_task_slots(runner: Runner = run_program) -> dict[str, tuple[str, ...]] | None:
    """The timer file's run times, each with its days. None with no file, or when a line
    isn't one this writes. Never raises. `runner` is unused: the file says it all."""
    try:
        lines = (UNIT_DIR / TIMER).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    slots: dict[str, set[str]] = {}
    for line in lines:
        key, _, value = line.partition("=")
        if key.strip() != "OnCalendar":
            continue
        found = _CALENDAR.match(value.strip())
        if not found:
            return None
        days = {day.lower() for day in found[1].split(",")} if found[1] else set(DAYS)
        if not days <= set(DAYS):
            return None
        slots.setdefault(found[2], set()).update(days)
    return {at: tuple(day for day in DAYS if day in slots[at]) for at in sorted(slots)}


def _timer_text(old: str, plan: dict) -> str:
    """`old` with its OnCalendar lines replaced by one per planned time."""
    days = "" if plan["daily"] else ",".join(d.capitalize() for d in plan["days"]) + " "
    calendar = [f"OnCalendar={days}*-*-* {t}:00" for t in plan["times"]]
    lines = old.splitlines()
    spots = [i for i, line in enumerate(lines) if line.startswith("OnCalendar=")]
    if spots:
        first = spots[0]
    elif "[Timer]" in lines:
        first = lines.index("[Timer]") + 1
    else:
        raise TaskError(f"{TIMER} has no [Timer] section")
    kept = [line for line in lines if not line.startswith("OnCalendar=")]
    return "\n".join(kept[:first] + calendar + kept[first:]) + "\n"


def _write(path: Path, text: str) -> None:
    temp = path.with_suffix(".timer.tmp")
    temp.write_text(text, encoding="utf-8")
    os.replace(temp, path)


def skip_missed() -> None:
    """Mark the timer as having just run, so starting it doesn't fire a time that passed.

    Stop the timer first: reloading a running one fires such a time at once, and
    `clean --what=state` alone doesn't prevent it (systemd remembers the last run in memory).
    """
    STAMP_DIR.mkdir(parents=True, exist_ok=True)
    (STAMP_DIR / f"stamp-{TIMER}").touch()


def _reload(runner: Runner, enabled: bool) -> None:
    """Load the changed file, and start the timer again if it's enabled."""
    _checked(runner, "daemon-reload")
    if enabled:
        skip_missed()
        _checked(runner, "start", TIMER)


def apply_plan(plan: dict, runner: Runner = run_program) -> str:
    """Set the timer's times from `plan` ({times, days, daily}).

    Returns 'applied', or 'missing' when there's no timer. Raises TaskError otherwise, with the
    old file put back.
    """
    path = UNIT_DIR / TIMER
    if not path.is_file():
        return "missing"
    old = path.read_text(encoding="utf-8")
    text = _timer_text(old, plan)
    state = read_task_state(runner)
    if state == "unknown":  # taken as off, an enabled timer would be reloaded while it runs
        raise TaskError(f"systemd didn't say whether {TIMER} is on")
    enabled = state == "on"
    try:
        if enabled:
            _checked(runner, "stop", TIMER)
        _write(path, text)
        _reload(runner, enabled)
    except (TaskError, OSError) as err:
        _write(path, old)
        _systemctl(runner, "daemon-reload")
        if enabled:
            _systemctl(runner, "start", TIMER)
        raise TaskError(str(err)) from err
    return "applied"


def start_task(runner: Runner = run_program) -> None:
    """Start a run now. Raises TaskError when systemd refuses."""
    _checked(runner, "start", "--no-block", SERVICE)


def service_is_running(runner: Runner = run_program) -> bool:
    """True while a run's service is starting, running or stopping."""
    code, out, _ = _systemctl(runner, "show", SERVICE, "-p", "ActiveState", "--value")
    return code == 0 and out.strip() in _RUNNING_STATES
