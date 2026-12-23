"""The job hunt page's three commands per OS: the run's status, start and stop.

Windows keeps the .ps1 scripts and the scheduled task; elsewhere the `jobhunt` CLI does it.
"""

import sys
from pathlib import Path

from signal_console.server.tool_pages.frame import tool_argv

TOOL = "jobhunt"
_POWERSHELL = ["powershell", "-NoProfile", "-NonInteractive"]


def _script(repo_root: Path, name: str) -> list[str]:
    path = str(repo_root / "tools" / TOOL / name)
    return [*_POWERSHELL, "-ExecutionPolicy", "Bypass", "-File", path]


def status_argv(repo_root: Path) -> list[str]:
    """The command that prints the run's {words, fix, command} line."""
    if sys.platform == "win32":
        return _script(repo_root, "status.ps1")
    return tool_argv(TOOL, TOOL, "status")


def start_argv(task_name: str) -> list[str]:
    """The command that starts a run. `task_name` must already be checked: on Windows it goes
    into a PowerShell command string."""
    if sys.platform == "win32":
        return [*_POWERSHELL, "-Command", f"Start-ScheduledTask -TaskName '{task_name}'"]
    return tool_argv(TOOL, TOOL, "run")


def stop_argv(repo_root: Path) -> list[str]:
    """The command that stops the current run."""
    if sys.platform == "win32":
        return _script(repo_root, "stop.ps1")
    return tool_argv(TOOL, TOOL, "stop")
