"""Asking systemd about Signal's user units: is one installed for this checkout, and start it.

The rule everywhere: exactly one server, systemd's when its unit is installed. So "couldn't
tell" raises OSError and is never read as "no unit". Stdlib only: the restart helper uses it.
"""

import re
import subprocess
import sys
from pathlib import Path

from signal_console.paths import REPO_ROOT

# Where setup writes its units (tools/setup, autostart/backends/unit_files.py).
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
SYSTEMCTL_TIMEOUT_S = 10.0


def systemctl(*args: str) -> subprocess.CompletedProcess[str]:
    """One `systemctl --user` call.

    Raises:
        OSError: systemctl isn't there or didn't answer in time.
    """
    try:
        return subprocess.run(
            ["systemctl", "--user", *args],
            capture_output=True,
            text=True,
            timeout=SYSTEMCTL_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise OSError("systemctl didn't answer") from error


def show(unit: str, properties: str) -> dict[str, str]:
    """The unit's `properties` (comma-separated) by name.

    Raises:
        OSError: systemd couldn't be asked.
    """
    shown = systemctl("show", f"--property={properties}", unit)
    if shown.returncode != 0:
        raise OSError(f"systemctl couldn't show {unit}: {shown.stderr.strip()}")
    return dict(line.split("=", 1) for line in shown.stdout.splitlines() if "=" in line)


def runs_this_checkout(unit: str, tool: str) -> bool:
    """True when `unit` is installed and runs tools/<tool> of this checkout.

    Its WorkingDirectory is this checkout, or its ExecStart's --project is that tool folder
    exactly. False off Linux, when it isn't installed, or when it is another checkout's
    (whose server writes its token where this one can't read it).

    Raises:
        OSError: A unit file is there but systemd couldn't be asked about it.
    """
    if sys.platform == "win32":
        return False
    try:
        values = show(unit, "WorkingDirectory,ExecStart")
    except OSError:
        if _has_unit_file(unit):
            raise
        return False
    root = REPO_ROOT.resolve()
    folder = values.get("WorkingDirectory", "")
    if folder and Path(folder).resolve() == root:
        return True
    words = values.get("ExecStart", "").split()
    projects = [
        Path(value) for flag, value in zip(words, words[1:], strict=False) if flag == "--project"
    ]
    return any(p.is_absolute() and p.resolve() == root / "tools" / tool for p in projects)


def start_unit(unit: str) -> None:
    """Ask systemd to start the unit; the caller waits for its server to answer.

    Raises:
        OSError: systemd didn't take the start.
    """
    started = systemctl("start", "--no-block", unit)
    if started.returncode != 0:
        raise OSError(f"systemctl couldn't start {unit}: {started.stderr.strip()}")


def _has_unit_file(unit: str) -> bool:
    # An instance (name@8790.service) is installed as its template (name@.service).
    template = re.sub(r"@[^.]*\.", "@.", unit)
    return (UNIT_DIR / unit).exists() or (UNIT_DIR / template).exists()
