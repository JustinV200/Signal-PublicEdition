"""Start the daemon through its systemd unit, when setup installed one for this checkout.

The rule: exactly one daemon, systemd's when its unit is installed. So "couldn't tell"
raises OSError and is never read as "no unit". The console has the same few lines
(signal_console/systemd_unit.py); tools share no code.
"""

import subprocess
import sys
from pathlib import Path

from claude_sessions.config import REPO_ROOT

# Setup's unit for the daemon (tools/setup, autostart); it serves the default port.
UNIT = "signal-sessions.service"
UNIT_DIR = Path.home() / ".config" / "systemd" / "user"
SYSTEMCTL_TIMEOUT_S = 10.0


def start_installed() -> bool:
    """Ask systemd to start this checkout's unit; the caller waits for the daemon to answer.

    The unit is this checkout's when its WorkingDirectory is, or its ExecStart's --project
    is this tools/sessions exactly. Another checkout's daemon writes its token elsewhere.

    Returns:
        False off Linux or when this checkout has no unit installed.

    Raises:
        OSError: systemd couldn't be asked about an installed unit, or didn't start it.
    """
    if sys.platform == "win32":
        return False
    try:
        shown = _systemctl("show", "--property=WorkingDirectory,ExecStart", UNIT)
    except OSError:
        if (UNIT_DIR / UNIT).exists():
            raise
        return False
    values = dict(line.split("=", 1) for line in shown.splitlines() if "=" in line)
    root = REPO_ROOT.resolve()
    folder = values.get("WorkingDirectory", "")
    words = values.get("ExecStart", "").split()
    projects = [
        Path(value) for flag, value in zip(words, words[1:], strict=False) if flag == "--project"
    ]
    if not (
        (folder and Path(folder).resolve() == root)
        or any(p.is_absolute() and p.resolve() == root / "tools" / "sessions" for p in projects)
    ):
        return False
    _systemctl("start", "--no-block", UNIT)
    return True


def _systemctl(*args: str) -> str:
    """One `systemctl --user` call's output; OSError when it failed or didn't answer."""
    try:
        done = subprocess.run(
            ["systemctl", "--user", *args],
            capture_output=True,
            text=True,
            timeout=SYSTEMCTL_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise OSError("systemctl didn't answer") from error
    if done.returncode != 0:
        raise OSError(f"systemctl {args[0]} {UNIT} failed: {done.stderr.strip()}")
    return done.stdout
