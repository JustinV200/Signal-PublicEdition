"""Refuse an in-place restore while a Signal daemon or tool server runs from this checkout.

Every one runs from `<repo>/tools/<tool>/.venv/` (on Windows the process's executable, on Linux
the first word of its command line).
"""

import contextlib
import json
import os
import sys
from pathlib import Path

from signal_backup import proc
from signal_backup.errors import BackupError, RestoreRefused

_LIST_TIMEOUT_S = 120.0
_PROC = Path("/proc")
_POWERSHELL = (
    "Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,ExecutablePath | "
    "ConvertTo-Json -Compress"
)


def refuse_if_tools_run(repo_root: Path) -> None:
    """Raise if any process but ours (and those that started us) runs from a tool's virtualenv.

    Raises:
        RestoreRefused: One does, or the processes can't be listed.
    """
    try:
        processes = list_processes()
        names = _tools_running(repo_root, processes)
    except (OSError, ValueError, KeyError, TypeError, BackupError) as error:
        raise RestoreRefused(
            f"couldn't list the running programs, so nothing was restored: {error}"
        ) from error
    if names:
        raise RestoreRefused(
            f"these Signal tools are running: {', '.join(names)}. Stop their daemons and close "
            "Claude Code sessions (their tool servers count too), then run the restore again."
        )


def list_processes() -> list[tuple[int, int, str]]:
    """Every process as (pid, parent pid, program path or "").

    Raises:
        OSError, ValueError, BackupError: The list couldn't be read.
    """
    return _windows_processes() if sys.platform == "win32" else _linux_processes()


def _windows_processes() -> list[tuple[int, int, str]]:
    powershell = Path(
        os.environ.get("SYSTEMROOT", r"C:\Windows"),
        "System32",
        "WindowsPowerShell",
        "v1.0",
        "powershell.exe",
    )
    command = [str(powershell), "-NoProfile", "-NonInteractive", "-Command", _POWERSHELL]
    done = proc.run_program(command, timeout_s=_LIST_TIMEOUT_S)
    if done.code != 0:
        raise BackupError(f"PowerShell exit code {done.code}")
    return [
        (item["ProcessId"], item["ParentProcessId"], item["ExecutablePath"] or "")
        for item in json.loads(done.out)
    ]


def _linux_processes() -> list[tuple[int, int, str]]:
    found = []
    for folder in _PROC.iterdir():
        if not folder.name.isdigit():
            continue
        try:
            words = (folder / "cmdline").read_bytes().split(b"\0")
            # The name in stat may hold spaces and brackets; the fields start after the last one.
            parent = int((folder / "stat").read_text().rsplit(")", 1)[1].split()[1])
        except FileNotFoundError:
            continue  # it ended while we looked
        program = os.fsdecode(words[0])
        if program and not os.path.isabs(program) and "/" in program:
            # Another user's process refuses this, and isn't one of this user's tools.
            with contextlib.suppress(OSError):
                program = os.path.join(os.readlink(folder / "cwd"), program)
        found.append((int(folder.name), parent, os.path.normpath(program) if program else ""))
    return found


def _tools_running(repo_root: Path, processes: list[tuple[int, int, str]]) -> list[str]:
    parents = {pid: parent for pid, parent, _ in processes}
    ours = set()
    pid = os.getpid()
    while pid and pid not in ours:
        ours.add(pid)
        pid = parents.get(pid, 0)
    # Both spellings: the checkout may be reached through a link.
    prefixes = {
        os.path.normcase(root / "tools") + os.sep for root in (repo_root, repo_root.resolve())
    }
    names = set()
    for pid, _, program in processes:
        if pid in ours or not program:
            continue
        path = os.path.normcase(program)
        for prefix in prefixes:
            if path.startswith(prefix):
                tool, _, rest = path.removeprefix(prefix).partition(os.sep)
                if rest.startswith(".venv" + os.sep):
                    names.add(tool)
    return sorted(names)
