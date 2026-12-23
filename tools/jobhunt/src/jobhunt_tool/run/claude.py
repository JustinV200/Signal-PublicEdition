"""Finds claude and runs it under the run's time limit (Linux)."""

import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from jobhunt_tool.run.run_log import RunLog

# Under the service's own timeout, so the runner ends the run and writes why (as run.ps1 does).
RUN_LIMIT_S = 165 * 60
# The code GNU timeout uses.
TIMEOUT_CODE = 124
_WAIT_STEP_S = 5


def find_claude(which: Callable[[str], str | None], home: Path) -> str | None:
    """claude's path: PATH, ~/.local/bin, then the newest VS Code extension's binary."""
    on_path = which("claude")
    if on_path:
        return on_path
    local = home / ".local" / "bin" / "claude"
    if local.is_file():
        return str(local)
    pattern = ".vscode/extensions/anthropic.claude-code-*/resources/native-binary/claude"
    bundled = sorted(home.glob(pattern), key=_extension_version, reverse=True)
    return str(bundled[0]) if bundled else None


def _extension_version(binary: Path) -> tuple[int, ...]:
    """(2, 1, 3) from .../anthropic.claude-code-2.1.3-linux-x64/resources/native-binary/claude."""
    try:
        return tuple(int(part) for part in binary.parents[2].name.split("-")[2].split("."))
    except (IndexError, ValueError):
        return (0,)


def _boot_time() -> float:
    # Counts time asleep and ignores clock changes, which neither wall time nor monotonic does.
    return time.clock_gettime(time.CLOCK_BOOTTIME)


def run_claude(
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    log_path: Path,
    limit_s: float = RUN_LIMIT_S,
    clock: Callable[[], float] = _boot_time,
) -> int:
    """Run claude with its output appended to the log. Returns its code, or 124 past the limit.

    Only claude itself is killed: the service ends whatever it started. Raises OSError when it
    can't be started.
    """
    with log_path.open("ab") as output:
        process = subprocess.Popen(
            argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=output, stderr=output
        )
        started = clock()
        while True:
            try:
                return process.wait(timeout=_WAIT_STEP_S)
            except subprocess.TimeoutExpired:
                if clock() - started <= limit_s:
                    continue
            RunLog(log_path).write(f"run passed {limit_s / 60:.0f} min; killing claude")
            process.kill()
            process.wait()
            return TIMEOUT_CODE
