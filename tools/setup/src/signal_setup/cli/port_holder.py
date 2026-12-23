"""Who listens on the console's port, in words, for the setup window's fallback line. Read-only.

When `console open` fails, the launcher says why in one line; the usual cause is
another checkout's console on the same port (both default to 8790). Setup is
stdlib only and can't use the console's own check (tools stay standalone), so
this asks the OS. Windows: PowerShell, as the console's register.ps1 does, for the
socket table and the listener's and its parent's exe paths (uv's venv launcher starts
the base Python as a child, so the venv path is on the parent). Linux: `ss -ltnpH`
for the pid, then /proc for its exe, its argv[0] (the venv's python is a symlink, so
exe alone shows the base Python) and its parent's. Nothing connects to the port, so no
key or token goes to whatever holds it.
"""

import json
import re
import subprocess
from pathlib import Path

from signal_setup import platforms

# A listener on these addresses blocks a 127.0.0.1 bind; prints {pid, name, paths} as JSON.
HOLDER_SCRIPT = r"""
$listener = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction SilentlyContinue |
    Where-Object { $_.LocalAddress -in '127.0.0.1', '0.0.0.0', '::' } | Select-Object -First 1
if (-not $listener) { return }
$holderId = $listener.OwningProcess
$holder = Get-CimInstance Win32_Process -Filter "ProcessId = $holderId"
$parent = if ($holder) {
    Get-CimInstance Win32_Process -Filter "ProcessId = $($holder.ParentProcessId)"
}
$paths = @(@($holder, $parent) | Where-Object { $_ } |
    ForEach-Object { $_.ExecutablePath } | Where-Object { $_ })
ConvertTo-Json -Compress @{ pid = $holderId; name = [string]$holder.Name; paths = $paths }
"""
LOOKUP_TIMEOUT_S = 20
# A checkout's console runs from <checkout>/tools/console/.venv (either slash).
CONSOLE_VENV = re.compile(r"^(.+?)[\\/]tools[\\/]console[\\/]\.venv[\\/]", re.IGNORECASE)
# `ss -ltnpH` row: the local address, then users:(("name",pid=N,fd=M)).
SS_ROW = re.compile(r"^LISTEN\s+\S+\s+\S+\s+(\S+)\s+\S+\s+users:\(\(\"([^\"]*)\",pid=(\d+)")
LOOPBACK_BLOCKERS = ("127.0.0.1", "0.0.0.0", "[::]", "*")


def port_holder_words(port: int, root: Path) -> str | None:
    """Who holds `port`, when it isn't this checkout's own console.

    Args:
        port: The console's port.
        root: This checkout's repo root.

    Returns:
        "another checkout's console, <its folder>", or "<program> (pid N)"; None when
        the port is free, this checkout's console holds it, or the lookup fails.
    """
    holder = _read_holder(port)
    if holder is None:
        return None
    paths = [path for path in holder.get("paths") or [] if isinstance(path, str)]
    own_venv = root / "tools" / "console" / ".venv"
    own_prefixes = {f"{own_venv}{sep}".casefold() for sep in ("\\", "/")}
    if any(path.casefold().startswith(tuple(own_prefixes)) for path in paths):
        return None
    for path in paths:
        match = CONSOLE_VENV.match(path)
        if match:
            return f"another checkout's console, {match.group(1)}"
    return f"{holder.get('name') or 'another program'} (pid {holder.get('pid')})"


def parse_ss(output: str, port: int) -> tuple[int, str] | None:
    """(pid, name) of the listener on `port` that blocks a 127.0.0.1 bind, from `ss -ltnpH`."""
    for line in output.splitlines():
        match = SS_ROW.match(line.strip())
        if not match:
            continue
        address, name, pid = match.groups()
        host, _, listen_port = address.rpartition(":")
        if listen_port == str(port) and host in LOOPBACK_BLOCKERS:
            return int(pid), name
    return None


def _proc_paths(pid: int) -> tuple[list[str], int]:
    """A process's exe and argv[0] paths, and its parent's pid (0 when unreadable)."""
    proc, paths, parent = Path("/proc") / str(pid), [], 0
    try:
        paths.append(str((proc / "exe").readlink()))
        argv0 = (proc / "cmdline").read_bytes().split(b"\0")[0].decode(errors="replace")
        paths.append(argv0)
        # stat is "pid (comm) state ppid ..."; comm may hold spaces, so split after the ")".
        parent = int((proc / "stat").read_text().rpartition(")")[2].split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return [path for path in paths if path], parent


def _read_holder_linux(port: int) -> dict | None:
    """The holder via `ss` and /proc; None when ss is missing, the port is free or unreadable."""
    try:
        result = subprocess.run(
            ["ss", "-ltnpH", f"sport = :{int(port)}"],
            capture_output=True, text=True, timeout=LOOKUP_TIMEOUT_S,
        )  # fmt: skip
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = parse_ss(result.stdout, port)
    if found is None:
        return None
    pid, name = found
    paths, parent = _proc_paths(pid)
    if parent > 1:
        paths += _proc_paths(parent)[0]
    return {"pid": pid, "name": name, "paths": paths}


def _read_holder(port: int) -> dict | None:
    if platforms.current() != platforms.WINDOWS:
        return _read_holder_linux(port)
    # `port` is an int, so it can't change the script. A failed lookup only costs the
    # detail: the caller still says the window couldn't open.
    script = f"$Port = {int(port)}\n{HOLDER_SCRIPT}"
    command = ["powershell", "-NoProfile", "-NonInteractive", "-Command", script]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=LOOKUP_TIMEOUT_S)
        holder = json.loads(result.stdout) if result.stdout.strip() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return holder if isinstance(holder, dict) else None
