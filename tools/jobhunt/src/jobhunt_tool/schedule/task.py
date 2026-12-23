"""The Windows scheduled task: read its state, set its triggers, start it.

Every call goes through a `Runner` so tests pass a fake and never touch the real task.
"""

import json
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

from jobhunt_tool import paths
from jobhunt_tool.settings import DAYS

TASK_NAME = "Signal job applications"  # keep in step with install-schedule.ps1
Runner = Callable[[list[str], float], tuple[int, str, str]]  # (argv, timeout_s) -> (code, out, err)

_READ_TIMEOUT = 30.0
_APPLY_TIMEOUT = 120.0
# install-schedule.ps1 exits 3 when the task doesn't exist.
_EXIT_MISSING = 3
_DAILY, _WEEKLY = "MSFT_TaskDailyTrigger", "MSFT_TaskWeeklyTrigger"
# A weekly trigger's DaysOfWeek is a bit mask from Sunday = 1.
_DAY_BITS = {day: 1 << ((index + 1) % 7) for index, day in enumerate(DAYS)}
_ON_STATES = ("Ready", "Running", "Queued")


class TaskError(RuntimeError):
    """Task Scheduler refused a change; the message is its last error line."""


def run_program(argv: list[str], timeout_s: float) -> tuple[int, str, str]:
    """Run argv with no console window. A missing program or a timeout comes back as code -1."""
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        done = subprocess.run(
            argv, capture_output=True, text=True, timeout=timeout_s, creationflags=flags
        )
    except (OSError, subprocess.SubprocessError) as err:
        return -1, "", str(err)
    return done.returncode, done.stdout, done.stderr


def _powershell(command: str) -> list[str]:
    return ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]


def _last_line(*texts: str) -> str:
    lines = [line.strip() for text in texts for line in text.splitlines() if line.strip()]
    return lines[-1] if lines else "no details"


def read_task_state(runner: Runner = run_program) -> str:
    """'on' (Ready/Running/Queued), 'off' (Disabled), 'missing' or 'unknown'. Never raises."""
    command = (
        f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        "if ($t) { [string]$t.State } else { 'missing' }"
    )
    code, out, _ = runner(_powershell(command), _READ_TIMEOUT)
    state = out.strip()
    if code != 0:
        return "unknown"
    if state == "missing":
        return "missing"
    if state in _ON_STATES:
        return "on"
    return "off" if state == "Disabled" else "unknown"


def read_task_times(runner: Runner = run_program) -> list[str] | None:
    """The task's trigger start times as sorted, distinct HH:MM, or None when unknown (no task,
    a read that failed, or output that isn't a list of times). Never raises."""
    command = (
        f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        "if ($t) { ConvertTo-Json -InputObject @($t.Triggers | ForEach-Object "
        "{ ([datetime]$_.StartBoundary).ToString('HH:mm') }) -Compress } else { 'null' }"
    )
    code, out, _ = runner(_powershell(command), _READ_TIMEOUT)
    try:
        times = json.loads(out) if code == 0 else None
    except ValueError:
        return None
    if not isinstance(times, list) or not all(isinstance(t, str) for t in times):
        return None
    return sorted(set(times))


def read_task_slots(runner: Runner = run_program) -> dict[str, tuple[str, ...]] | None:
    """The task's run times, each with its days. Never raises, and changes nothing.

    None when unknown: no task, a read that failed, or a trigger that isn't plain daily or
    weekly (every other day, repeating, with an end), so nobody takes a guess for a fact.
    """
    command = (
        f"$t = Get-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction SilentlyContinue; "
        "if ($t) { ConvertTo-Json -InputObject @($t.Triggers | ForEach-Object { "
        "[pscustomobject]@{ at = ([datetime]$_.StartBoundary).ToString('HH:mm'); "
        "kind = $_.CimClass.CimClassName; days = [int]$_.DaysOfWeek; "
        "every = [int]$_.DaysInterval + [int]$_.WeeksInterval; on = [bool]$_.Enabled; "
        "extra = [string]$_.Repetition.Interval + [string]$_.EndBoundary } }) -Compress } "
        "else { 'null' }"
    )
    code, out, _ = runner(_powershell(command), _READ_TIMEOUT)
    try:
        triggers = json.loads(out) if code == 0 else None
        if not isinstance(triggers, list):
            return None
        slots: dict[str, set[str]] = {}
        for trigger in triggers:
            if trigger["on"]:
                slots.setdefault(trigger["at"], set()).update(_trigger_days(trigger))
    except (ValueError, KeyError, TypeError):
        return None
    return {at: tuple(day for day in DAYS if day in slots[at]) for at in sorted(slots)}


def _trigger_days(trigger: dict) -> list[str]:
    """The days one trigger runs on. Raises ValueError when it isn't plain daily or weekly."""
    if trigger["every"] == 1 and not trigger["extra"]:
        if trigger["kind"] == _DAILY:
            return list(DAYS)
        if trigger["kind"] == _WEEKLY:
            return [day for day, bit in _DAY_BITS.items() if trigger["days"] & bit]
    raise ValueError("not a plain daily or weekly trigger")


def apply_plan(plan: dict, runner: Runner = run_program) -> str:
    """Set the task's triggers from `plan` ({times, days, daily}).

    Returns 'applied', or 'missing' when there's no task. Raises TaskError otherwise.
    """
    state_dir = paths.TOOL_DIR / ".state"
    state_dir.mkdir(parents=True, exist_ok=True)
    plan_path = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=state_dir, suffix=".plan.json", delete=False, encoding="utf-8"
        ) as handle:
            plan_path = handle.name
            json.dump(plan, handle)
        script = str(paths.TOOL_DIR / "install-schedule.ps1")
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass"]
        argv += ["-File", script, "-TriggersOnly", "-PlanFile", plan_path]
        code, out, err = runner(argv, _APPLY_TIMEOUT)
    finally:
        if plan_path:
            Path(plan_path).unlink(missing_ok=True)
    if code == _EXIT_MISSING:
        return "missing"
    if code != 0:
        raise TaskError(_last_line(err, out))
    return "applied"


def start_task(runner: Runner = run_program) -> None:
    """Start the task now. Raises TaskError when Task Scheduler refuses."""
    code, out, err = runner(
        _powershell(f"Start-ScheduledTask -TaskName '{TASK_NAME}' -ErrorAction Stop"),
        _READ_TIMEOUT,
    )
    if code != 0:
        raise TaskError(_last_line(err, out))
