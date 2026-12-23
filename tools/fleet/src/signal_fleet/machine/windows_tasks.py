"""Signal's switches on Windows: every root task whose name starts with "Signal".

Task Scheduler's COM API through PowerShell, a copy of setup's backend (its commands reach only
its own tools). Unlike setup, no process tree is killed: windows_processes.py proves each
process, and each is ended by its exact pid after checking it's still the same one. The job
run's task is only ever disabled, never stopped.
"""

import json
import os
import re

from signal_fleet.errors import FleetError
from signal_fleet.machine.also import turn_on_also
from signal_fleet.machine.switches import (
    JOB_NAMES,
    Run,
    autostart_rows,
    restore_list,
    was_on_from,
)
from signal_fleet.machine.windows_processes import (
    Action,
    Process,
    ancestors_of,
    is_daemon,
    members_of,
    runs_action,
)
from signal_fleet.move import WasOn
from signal_fleet.paths import FleetPaths
from signal_fleet.proc import run_program

POWERSHELL_TIMEOUT_S = 120
CONSOLE_PREFIX = "Signal console"
# PowerShell reads each of these as a single quote; doubling one escapes it in a '...' string.
SINGLE_QUOTES = "'\u2018\u2019\u201a\u201b"
PREAMBLE = "$ErrorActionPreference = 'Stop'\n[Console]::OutputEncoding = [Text.Encoding]::UTF8\n"
ROOT_FOLDER = (
    "$service = New-Object -ComObject Schedule.Service; $service.Connect(); "
    "$folder = $service.GetFolder('\\')\n"
)
# Each Signal task with what it runs. A bare program (conhost.exe) is found on PATH, as Task
# Scheduler finds it.
LIST_TASKS = """
function Resolve-Program([string]$program) {
    $program = [Environment]::ExpandEnvironmentVariables($program)
    if ([IO.Path]::IsPathRooted($program)) { return $program }
    $found = Get-Command $program -CommandType Application -ErrorAction SilentlyContinue
    if ($found) { return @($found)[0].Source }
    return $program
}
ConvertTo-Json -Compress -Depth 5 -InputObject @($folder.GetTasks(1) |
    Where-Object { $_.Name -like 'Signal*' } | ForEach-Object { [pscustomobject]@{
        name = $_.Name; enabled = $_.Enabled; running = $_.GetInstances(0).Count -gt 0
        actions = @($_.Definition.Actions | ForEach-Object {
            [pscustomobject]@{ program = Resolve-Program $_.Path; arguments = [string]$_.Arguments }
        }) } })
"""
LIST_PROCESSES = """
ConvertTo-Json -Compress -InputObject @(Get-CimInstance Win32_Process | ForEach-Object {
    [pscustomobject]@{ pid = $_.ProcessId; parent = $_.ParentProcessId
        exe = [string]$_.ExecutablePath; command = [string]$_.CommandLine
        created = if ($_.CreationDate) { $_.CreationDate.ToFileTimeUtc() } else { 0 } } })
"""
# One process, only if it still is the one that was proven (a pid can be reused).
END_PROCESS = (
    "$p = Get-CimInstance Win32_Process -Filter 'ProcessId={pid}'\n"
    "if ($p -and $p.CreationDate.ToFileTimeUtc() -eq {created}) "
    "{{ Stop-Process -Id {pid} -Force -ErrorAction SilentlyContinue }}\n"
)


def quoted(text: str) -> str:
    """`text` as a single-quoted PowerShell string."""
    return "'" + "".join(c * 2 if c in SINGLE_QUOTES else c for c in text) + "'"


class WindowsSwitches:
    """The root folder's Signal tasks, through `run` (run_program, or a test's fake)."""

    def __init__(self, paths: FleetPaths, run: Run = run_program) -> None:
        self._paths = paths
        self._run = run

    def what_is_on(self) -> WasOn:
        tasks = self._tasks()
        return was_on_from(
            [t["name"] for t in tasks if t["enabled"]],
            [t["name"] for t in tasks if t["running"]],
            False,  # turning.py asks the port
            autostart_rows(self._paths, self._run),
        )

    def all_off(self) -> None:
        tasks = self._tasks()
        # The console first: it can start the others.
        tasks.sort(key=lambda t: not t["name"].startswith(CONSOLE_PREFIX))
        for task in tasks:
            if task["enabled"]:
                self._on_task(task["name"], ".Enabled = $false")
        stoppable = [t for t in tasks if not _is_job(t)]
        # Proven before anything stops: a dead launcher breaks the chain.
        processes = self._processes()
        doomed: dict[int, Process] = {}
        for task in stoppable:
            for p in members_of(processes, _actions(task), str(self._paths.repo_root)):
                doomed.setdefault(p.pid, p)
        doomed.pop(os.getpid(), None)
        if doomed:
            self._powershell(
                "".join(END_PROCESS.format(pid=p.pid, created=p.created) for p in doomed.values())
            )
        for task in stoppable:
            if task["running"]:
                self._on_task(task["name"], ".Stop(0)")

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
        return [
            (task["name"], _script_of(task)) for task in self._tasks() if task["name"] not in known
        ]

    def still_on(self) -> list[str]:
        tasks = self._tasks()
        left = [f"the task {t['name']}" for t in tasks if t["enabled"] or t["running"]]
        processes = self._processes()
        for task in tasks:
            if _is_job(task):
                continue
            for p in members_of(processes, _actions(task), str(self._paths.repo_root)):
                left.append(f"a process of {task['name']} (PID {p.pid})")
        return left

    def ancestors_it_would_stop(self) -> list[str]:
        actions = [a for task in self._tasks() for a in _actions(task)]
        return [
            f"PID {p.pid}"
            for p in ancestors_of(self._processes(), os.getpid())
            if runs_action(p, actions) or is_daemon(p)
        ]

    def exists(self, name: str) -> bool:
        return any(task["name"] == name for task in self._tasks())

    def is_running(self, name: str) -> bool:
        return any(task["name"] == name and task["running"] for task in self._tasks())

    def enable(self, name: str) -> None:
        self._on_task(name, ".Enabled = $true")

    def start(self, name: str) -> None:
        self._on_task(name, ".Run($null)")

    def _on_task(self, name: str, what: str) -> None:
        self._powershell(f"{ROOT_FOLDER}[void]($folder.GetTask({quoted(name)}){what})")

    def _tasks(self) -> list[dict]:
        return self._json(ROOT_FOLDER + LIST_TASKS)

    def _processes(self) -> list[Process]:
        return [Process(**row) for row in self._json(LIST_PROCESSES)]

    def _json(self, script: str) -> list[dict]:
        out = self._powershell(script)
        try:
            rows = json.loads(out or "[]")
        except ValueError:
            raise FleetError("PowerShell's answer couldn't be read") from None
        return [rows] if isinstance(rows, dict) else rows

    def _powershell(self, script: str) -> str:
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", PREAMBLE + script]
        done = self._run(argv, timeout_s=POWERSHELL_TIMEOUT_S)
        if done.code != 0:
            raise FleetError(f"Task Scheduler: {done.err.strip()[-500:]}")
        return done.out.decode("utf-8-sig", "replace")


def _actions(task: dict) -> list[Action]:
    listed = task.get("actions") or []
    # PowerShell unrolls a one-item array inside the row into a bare object.
    return [Action(**a) for a in ([listed] if isinstance(listed, dict) else listed)]


def _is_job(task: dict) -> bool:
    jobs = "\\tools\\jobhunt\\"
    return task["name"] in JOB_NAMES or any(jobs in a.arguments.casefold() for a in _actions(task))


def _script_of(task: dict) -> str:
    """The script file the task runs, or its program; never its arguments."""
    for action in _actions(task):
        found = re.search(r'-File\s+(?:"([^"]+)"|(\S+))', action.arguments)
        if found:
            return found.group(1) or found.group(2)
    return next((a.program for a in _actions(task)), "")
