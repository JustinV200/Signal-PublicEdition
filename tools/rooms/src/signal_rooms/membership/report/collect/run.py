"""Run one read-only local command for the report; any failure is None.

Part of membership/report/collect. Output can hold private data (`claude auth status` prints an
email), so it is never logged: a failure logs the program's name only.

The daemon's current folder can be a synced room folder, whose files other members write. So a
program is looked up on absolute PATH entries only, and every command runs in this repo.
"""

import contextlib
import json
import logging
import os
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

from signal_rooms.paths import REPO_ROOT
from signal_rooms.programs import find_program, system_program

log = logging.getLogger(__name__)
_KILL_TIMEOUT_S = 10.0
_FINAL_WAIT_S = 5.0  # for the pipes to close once the tree is killed
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console flash


def tool_command(tool: str, *args: str) -> list[str] | None:
    """The command that runs a sibling tool's own script, or None if it isn't installed.

    Not `uv run`: in a tool never synced it makes an empty .venv and then runs whatever program
    of that name is on PATH.
    """
    windows = sys.platform == "win32"
    scripts = REPO_ROOT / "tools" / tool / ".venv" / ("Scripts" if windows else "bin")
    script = scripts / (f"{tool}.exe" if windows else tool)
    return [str(script), *args] if script.is_file() else None


def run_text(command: list[str] | None, timeout_s: float) -> str | None:
    """The command's stdout, or None (no command, missing program, timeout or non-zero exit)."""
    if command is None:
        return None
    name = Path(command[0]).name
    program = find_program(command[0])
    if program is None:
        log.debug("report: %s isn't installed", name)
        return None
    text = _output([program, *command[1:]], timeout_s)
    if text is None:
        log.debug("report: %s failed", name)
    return text


def _output(argv: list[str], timeout_s: float) -> str | None:
    """Stdout of a zero exit, else None. A hung command is killed with all it started.

    `subprocess.run(timeout=)` won't do: on Windows it kills only the direct child and then
    waits without limit for a grandchild that still holds the pipe.
    """
    try:
        child = subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            encoding="utf-8",
            errors="replace",
            cwd=REPO_ROOT,
            creationflags=_NO_WINDOW,
            start_new_session=sys.platform != "win32",  # its own group, to kill as one
        )
    except OSError:
        return None
    try:
        text, _ = child.communicate(timeout=timeout_s)
    except (OSError, subprocess.SubprocessError):
        _kill_tree(child)
        # Bounded: a grandchild that escaped the kill must not stop every later report.
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            child.communicate(timeout=_FINAL_WAIT_S)
        return None
    return text if child.returncode == 0 else None


def _kill_tree(child: subprocess.Popen) -> None:
    """Kill the child and everything it started."""
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        if sys.platform == "win32":
            subprocess.run(
                [system_program("taskkill.exe"), "/T", "/F", "/PID", str(child.pid)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=_KILL_TIMEOUT_S,
                creationflags=_NO_WINDOW,
                check=False,
            )
        else:
            os.killpg(child.pid, signal.SIGKILL)
    with contextlib.suppress(OSError):
        child.kill()


def run_json(command: list[str] | None, timeout_s: float) -> Any | None:
    """The command's stdout parsed as JSON, or None."""
    text = run_text(command, timeout_s)
    if text is None:
        return None
    try:
        return json.loads(text)
    except (ValueError, RecursionError):
        log.debug("report: %s didn't print JSON", Path(command[0]).name)
        return None
