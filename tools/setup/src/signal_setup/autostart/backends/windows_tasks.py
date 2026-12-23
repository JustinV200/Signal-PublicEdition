"""Windows Task Scheduler through PowerShell: read, enable, disable, start, stop, remove and
re-time a task.

The Windows backend of the Scheduler protocol (scheduler.py), and the only code that
touches real Task Scheduler tasks. Each call runs one
short PowerShell script through the `run` function a Scheduler is given, so tests pass a
fake and never touch a real task. Every Signal task lives in the root folder ('\\').
"""

import json
import shutil
import subprocess
from collections.abc import Callable

from signal_setup.autostart.scheduler import TaskState
from signal_setup.autostart.when import when_from_windows

POWERSHELL_TIMEOUT_S = 120
# PowerShell reads each of these as a single quote; doubling one escapes it in a '...' string.
_SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"

# Task Scheduler's COM API throughout, never the *-ScheduledTask cmdlets: GetTask takes the
# exact name (-TaskName reads [, ], * and ? as wildcards), and GetInstances still counts the
# run of a disabled task, whose State reads Disabled even while its process runs.
_ROOT_FOLDER = (
    "$service = New-Object -ComObject Schedule.Service; $service.Connect(); "
    "$folder = $service.GetFolder('\\')\n"
)
# Lists every root-folder task as JSON [{name, enabled, running, next, last, result}] (an
# array even for one). Times are ISO 8601 with their offset in one fixed format. `next` is
# NextRunTime; a task with nothing coming up (a logon trigger, or disabled) reports a date
# before 2000, which becomes null. `last` is LastRunTime (null when it never ran, which
# also reads as a 1999 date) and `result` is LastTaskResult, an integer
# (words in result_words). `triggers` ([{type, start, every, days}]) is read only for
# Signal tasks, so the list doesn't open every root task's definition; when_from_windows
# turns it into the row's `when`. -Depth 5 keeps the trigger objects (the default 2 flattens them).
_TIME_FORMAT = "yyyy-MM-ddTHH:mm:sszzz"
# Invariant culture: a custom format's ":" and year follow the PC's locale otherwise.
_INVARIANT = "[Globalization.CultureInfo]::InvariantCulture"
_LIST_SCRIPT = (
    "function Iso($t) { if ($t.Year -gt 2000) "
    f"{{ ([DateTimeOffset]$t).ToString('{_TIME_FORMAT}', {_INVARIANT}) }} else {{ $null }} }}\n"
    "ConvertTo-Json -Compress -Depth 5 -InputObject @($folder.GetTasks(1) | "
    "ForEach-Object { [pscustomobject]@{ name = $_.Name; enabled = $_.Enabled; "
    "running = $_.GetInstances(0).Count -gt 0; "
    "next = if ($_.Enabled) { Iso $_.NextRunTime } else { $null }; "
    "last = Iso $_.LastRunTime; "
    "result = if ($_.LastRunTime.Year -gt 2000) { $_.LastTaskResult } else { $null }; "
    "triggers = if ($_.Name -like 'Signal*') { @($_.Definition.Triggers | ForEach-Object { "
    "[pscustomobject]@{ type = $_.Type; start = $_.StartBoundary; "
    "every = $_.Repetition.Interval; days = $_.DaysInterval } }) } else { @() } } })"
)
# Every process's command line as a JSON array of strings (processes with none are skipped).
# Non-ASCII becomes "?": PowerShell writes the OEM code page but run_powershell decodes
# cp1252, so a user folder like Jürgen would crash the decode; the markers are ASCII.
_COMMAND_LINES_SCRIPT = (
    "ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | "
    "Where-Object { $_.CommandLine } | ForEach-Object { "
    r"[string]$_.CommandLine -replace '[^\x20-\x7e]', '?' })"
)
# An action's program as a full path: Task Scheduler takes a bare name (jobhunt's
# conhost.exe) and finds it on PATH, so a bare one is looked up the same way.
RESOLVE_PROGRAM = """
function Resolve-Program([string]$program) {
    $program = [Environment]::ExpandEnvironmentVariables($program)
    if ([IO.Path]::IsPathRooted($program)) { return $program }
    $found = Get-Command $program -CommandType Application -ErrorAction SilentlyContinue
    if ($found) { return @($found)[0].Source }
    return $program
}
"""
# Ends the task's processes, then the task. Stopping the task alone kills only its first
# process (uvw.exe) and leaves the daemon's pythonw alive (see tools/rcs/unregister.ps1),
# so each process running an action's own command line is ended with its whole tree. An
# action with no arguments matches nothing, so no unrelated process of that program dies.
# (Filled with str.format, so its own braces are doubled; RESOLVE_PROGRAM goes in front.)
_STOP_SCRIPT = """
$task = $folder.GetTask({name})
$processes = Get-CimInstance Win32_Process
foreach ($action in $task.Definition.Actions) {{
    if (-not $action.Arguments) {{ continue }}
    $exe = Resolve-Program $action.Path
    $processes | Where-Object {{
        $_.ExecutablePath -eq $exe -and $_.CommandLine -and
            $_.CommandLine.Contains($action.Arguments)
    }} | ForEach-Object {{ taskkill.exe /T /F /PID $_.ProcessId | Out-Null }}
}}
$task.Stop(0)
"""

# Task Scheduler's TASK_TRIGGER_DAILY and TASK_UPDATE (RegisterTaskDefinition keeps the
# task's name and replaces its definition: the principal and settings stay as they are).
_TRIGGER_DAILY, _TASK_UPDATE = 2, 4
# Load a task's definition, and register it back after the edit. (The edit scripts are
# filled with str.format, so their own braces are doubled.)
_LOAD_TASK = "$task = $folder.GetTask({name}); $def = $task.Definition\n"
_SAVE_TASK = (
    f"[void]$folder.RegisterTaskDefinition($task.Name, $def, {_TASK_UPDATE}, $null, $null, "
    "$def.Principal.LogonType)"
)
# One daily trigger per time. The StartBoundary carries no zone, so the run stays at local
# time across DST (as mail-digest/register.ps1 sets it).
_DAILY_SCRIPT = (
    _LOAD_TASK
    + "$def.Triggers.Clear()\n"
    + "foreach ($at in @({times})) {{\n"
    + f"    $t = $def.Triggers.Create({_TRIGGER_DAILY}); $t.DaysInterval = 1\n"
    + "    $t.StartBoundary = ([datetime]::Today.Add([TimeSpan]::Parse($at))).ToString('s', "
    + _INVARIANT
    + ")\n}}\n"
    + _SAVE_TASK
)
_INTERVAL_SCRIPT = (
    _LOAD_TASK
    + "$def.Triggers | ForEach-Object {{ $_.Repetition.Interval = 'PT{minutes}M' }}\n"
    + _SAVE_TASK
)

# SCHED_S_TASK_RUNNING and SCHED_S_TASK_QUEUED: no result yet
IN_FLIGHT_RESULTS = (0x41301, 0x41325)
RunScript = Callable[[str], str]


def run_powershell(script: str) -> str:
    """Run `script` in Windows PowerShell and return its stdout.

    Raises:
        RuntimeError: PowerShell is missing, timed out, or the script failed (its error as
            the message).
    """
    exe = shutil.which("powershell")
    if exe is None:
        raise RuntimeError("PowerShell isn't on PATH")
    script = "$ErrorActionPreference = 'Stop'\n" + script
    try:
        result = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=POWERSHELL_TIMEOUT_S,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(f"PowerShell took over {POWERSHELL_TIMEOUT_S} s") from error
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"PowerShell exited {result.returncode}")
    return result.stdout


def result_words(code: int | None) -> str | None:
    """A task's LastTaskResult as "ok" (0), "failed" (any other finished result), or None
    when it never ran or is still going (running, 0x41301, or queued, 0x41325)."""
    if code is None or code in IN_FLIGHT_RESULTS:
        return None
    return "ok" if code == 0 else "failed"


def quoted(text: str) -> str:
    """`text` as a single-quoted PowerShell string: each kind of single quote is doubled."""
    return "'" + "".join(c * 2 if c in _SINGLE_QUOTES else c for c in text) + "'"


class WindowsScheduler:
    """The root folder's scheduled tasks, through `run` (run_powershell, or a test's fake)."""

    def __init__(self, run: RunScript = run_powershell) -> None:
        self._run = run

    def _run_on_root(self, script: str) -> str:
        """Run `script` with $folder set to Task Scheduler's root folder."""
        return self._run(_ROOT_FOLDER + script)

    def states(self) -> dict[str, TaskState]:
        """Each root-folder task's name and state."""
        rows = json.loads(self._run_on_root(_LIST_SCRIPT) or "[]")
        for row in rows:
            # PowerShell unrolls a one-item array inside the row into a bare object.
            if isinstance(row.get("triggers"), dict):
                row["triggers"] = [row["triggers"]]
        return {
            row["name"]: TaskState(
                row["enabled"],
                row["running"],
                row.get("next"),
                row.get("last"),
                result_words(row.get("result")),
                when_from_windows(row.get("triggers") or []),
            )
            for row in rows
        }

    def command_lines(self) -> list[str]:
        """Every running process's command line, to spot a daemon started by hand."""
        try:
            lines = json.loads(self._run(_COMMAND_LINES_SCRIPT) or "[]")
        except ValueError:  # undecodable or unparsable output reads as "not started by hand"
            return []
        # PowerShell unrolls a one-item array into a bare string.
        return [lines] if isinstance(lines, str) else [x for x in lines if isinstance(x, str)]

    def _set_enabled(self, name: str, enabled: bool) -> None:
        """Set whether the task called `name` starts on its trigger."""
        flag = "$true" if enabled else "$false"
        self._run_on_root(f"$folder.GetTask({quoted(name)}).Enabled = {flag}")

    def enable(self, name: str) -> None:
        """Let the task start on its trigger again."""
        self._set_enabled(name, True)

    def disable(self, name: str) -> None:
        """Keep the task but stop its trigger starting it. A running process keeps running."""
        self._set_enabled(name, False)

    def start(self, name: str) -> None:
        """Start the task now (its MultipleInstances setting still applies)."""
        self._run_on_root(f"[void]$folder.GetTask({quoted(name)}).Run($null)")

    def stop(self, name: str) -> None:
        """End the task's running processes (whole trees) and the task itself."""
        self._run_on_root(RESOLVE_PROGRAM + _STOP_SCRIPT.format(name=quoted(name)))

    def remove(self, name: str) -> None:
        """Delete the task. A running process keeps running."""
        self._run_on_root(f"$folder.DeleteTask({quoted(name)}, 0)")

    def set_daily(self, name: str, times: list[str]) -> None:
        """Replace the task's triggers with one daily trigger per "HH:MM" (validated by
        parse_when; still quoted)."""
        listed = ", ".join(quoted(t) for t in times)
        self._run_on_root(_DAILY_SCRIPT.format(name=quoted(name), times=listed))

    def set_interval(self, name: str, minutes: int) -> None:
        """Set the repeat interval of the task's trigger."""
        self._run_on_root(_INTERVAL_SCRIPT.format(name=quoted(name), minutes=int(minutes)))
