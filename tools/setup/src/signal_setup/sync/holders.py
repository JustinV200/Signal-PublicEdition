"""Who holds a project's venv files, and whose they are. Read-only, stdlib only.

Windows can't replace an exe a process runs from (os error 32), so a sync that hits it asks
who that is. Like cli/port_holder.py this asks the OS and connects to nothing. Windows:
PowerShell `Get-CimInstance Win32_Process` for the whole process table. Linux: /proc.
A holder is a process whose exe (or argv[0] on Linux, where a venv python is a symlink) is
under `<project>/.venv`. Its parent chain, nearest first, says whose it is: the sessions
daemon's agents, the console, a VS Code or terminal session, or none of those.
"""

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path

from signal_setup import platforms

# Kinds of holder; each gets its own steps (sync/plan.py).
DAEMON, CONSOLE, SESSIONS, EDITOR, OTHER = "daemon", "console", "sessions", "editor", "other"
SIGNAL_KINDS = frozenset({DAEMON, CONSOLE, SESSIONS})
LOOKUP_TIMEOUT_S = 30
# Programs a person starts a Claude session from; one in the chain means "not Signal's".
EDITOR_NAMES = frozenset(
    {"code.exe", "code", "windowsterminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
     "pwsh", "bash", "zsh", "fish", "sh"}
)  # fmt: skip
MAX_CHAIN = 40
PROCESS_SCRIPT = (
    "@(Get-CimInstance Win32_Process | ForEach-Object { [pscustomobject]@{"
    "pid=$_.ProcessId; ppid=$_.ParentProcessId; name=$_.Name; "
    "exe=$_.ExecutablePath; cmd=$_.CommandLine} }) | ConvertTo-Json -Compress"
)


@dataclass(frozen=True)
class Holder:
    """One process holding the venv: its pid, name and kind, and whether it's Signal's."""

    pid: int
    name: str
    kind: str

    @property
    def is_signal(self) -> bool:
        """True for Signal's own processes (its daemons, the console, the agent tree)."""
        return self.kind in SIGNAL_KINDS


def _norm(path: object) -> str:
    """A path as lower-case text with forward slashes, for prefix checks."""
    return str(path or "").replace("\\", "/").casefold()


def _under(path: object, folder: Path) -> bool:
    """True when `path` is inside `folder`."""
    return _norm(path).startswith(_norm(folder).rstrip("/") + "/")


def _proc_record(pid: int) -> dict | None:
    """One /proc entry as a process row; None when it vanished or can't be read."""
    proc = Path("/proc") / str(pid)
    try:
        exe = str((proc / "exe").readlink())
        argv = (proc / "cmdline").read_bytes().split(b"\0")
        stat = (proc / "stat").read_text().rpartition(")")[2].split()
        name = (proc / "comm").read_text().strip()
    except (OSError, ValueError):
        return None
    return {"pid": pid, "ppid": int(stat[1]), "name": name, "exe": exe,
            "cmd": " ".join(a.decode(errors="replace") for a in argv)}  # fmt: skip


def read_processes() -> list[dict]:
    """Every process as {pid, ppid, name, exe, cmd}; [] when the lookup fails."""
    if platforms.current() != platforms.WINDOWS:
        pids = [int(p.name) for p in Path("/proc").iterdir() if p.name.isdigit()]
        return [row for row in map(_proc_record, pids) if row]
    command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", PROCESS_SCRIPT]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=LOOKUP_TIMEOUT_S)
        rows = json.loads(result.stdout) if result.stdout.strip() else []
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return []
    return [row for row in rows if isinstance(row, dict)]


def _first_owner(proc: dict, by_pid: dict[int, dict], root: Path) -> str:
    """The kind of the nearest thing in `proc`'s chain (itself first) that tells whose it is."""
    sessions_venv = root / "tools" / "sessions" / ".venv"
    console_venv = root / "tools" / "console" / ".venv"
    seen: set[int] = set()
    while proc and proc["pid"] not in seen and len(seen) < MAX_CHAIN:
        seen.add(proc["pid"])
        if _under(proc.get("exe"), sessions_venv) or _under(proc.get("cmd"), sessions_venv):
            return SESSIONS
        if _under(proc.get("exe"), console_venv) or _under(proc.get("cmd"), console_venv):
            return CONSOLE
        if _norm(proc.get("name")) in EDITOR_NAMES:
            return EDITOR
        proc = by_pid.get(proc.get("ppid"))
    return OTHER


def _runs_from(row: dict, venv: Path) -> bool:
    """True when the process's exe, or argv[0] (a symlink on Linux), is in `venv`."""
    first = (row.get("cmd") or "").lstrip('"').split(" ")[0]
    return _under(row.get("exe"), venv) or _under(first, venv)


def pids_under(venv: Path, processes: list[dict]) -> list[int]:
    """The pids of the processes running from `venv`, sorted."""
    return sorted(int(row["pid"]) for row in processes if _runs_from(row, venv))


def find_holders(
    project: Path, root: Path, processes: list[dict], daemon_tools: frozenset[str]
) -> list[Holder]:
    """The processes whose exe is under `<project>/.venv`, each with its kind.

    Args:
        project: the project folder being synced.
        root: the repo root (tells the sessions daemon's and the console's venvs).
        processes: read_processes()'s rows.
        daemon_tools: tools that have a setup autostart task (their own daemon).
    """
    venv = project / ".venv"
    by_pid = {row["pid"]: row for row in processes if "pid" in row}
    found = []
    for row in processes:
        if not _runs_from(row, venv):
            continue
        owner = _first_owner(row, by_pid, root)
        # A tool's own daemon is started by a wrapper shell, so an editor-looking parent is
        # no proof of a person's session; an MCP server (`... mcp`) never is the daemon.
        is_daemon = project.name in daemon_tools and " mcp" not in f" {row.get('cmd') or ''} "
        kind = DAEMON if owner in (EDITOR, OTHER) and is_daemon else owner
        found.append(Holder(int(row["pid"]), str(row.get("name") or "?"), kind))
    return found
