"""Thin calls to `systemctl --user` and `systemd-run --user`, with a time limit.

Used by the wake timer, the keeper unit and sleepmode.shared's detached start.
"""

import subprocess
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

SYSTEMD_TIMEOUT_S = 15.0
_CALENDAR_FORMAT = "%Y-%m-%d %H:%M:%S"

RunCommand = Callable[[list[str]], subprocess.CompletedProcess[str]]


def run_command(args: list[str]) -> subprocess.CompletedProcess[str]:
    """Run a systemd command, capturing its output.

    Raises:
        OSError: It couldn't be started.
        subprocess.TimeoutExpired: It ran past SYSTEMD_TIMEOUT_S.
    """
    return subprocess.run(
        args,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        timeout=SYSTEMD_TIMEOUT_S,
    )


def run_systemctl(
    args: list[str], run: RunCommand = run_command
) -> subprocess.CompletedProcess[str]:
    """`systemctl --user <args>`; the caller reads the exit code (raises as run_command)."""
    return run(["systemctl", "--user", *args])


def run_unit(
    name: str,
    command: Sequence[str],
    *,
    cwd: Path,
    properties: Sequence[str] = (),
    timer_at: datetime | None = None,
    run: RunCommand = run_command,
) -> None:
    """Start command as a transient user unit, or set a one-shot timer for it.

    Args:
        name: The unit's name, without a suffix.
        command: The argv to run.
        cwd: Its working directory.
        properties: Service properties ("Key=value").
        timer_at: Run it once at this local time instead of now.

    Raises:
        OSError: systemd-run refused (for example the name is taken) or couldn't run.
        subprocess.TimeoutExpired: It hung.
    """
    args = ["systemd-run", "--user", "--quiet", "--collect", f"--unit={name}"]
    args.append(f"--working-directory={cwd}")
    args += [f"--property={item}" for item in properties]
    if timer_at is not None:
        args.append(f"--on-calendar={timer_at.strftime(_CALENDAR_FORMAT)}")
        args.append("--timer-property=AccuracySec=1s")
    completed = run([*args, "--", *command])
    if completed.returncode != 0:
        words = (completed.stderr or completed.stdout or "").strip()
        raise OSError(f"systemd-run couldn't start {name}: {words}")
