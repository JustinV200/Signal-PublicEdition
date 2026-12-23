"""run_tool: run another Signal tool's CLI as its own process and capture what it says.

The scheduler reaches every other tool through its CLI (D14), never by importing it:
`uv run [--env-file .env] --project tools/<tool> --frozen --no-sync <tool> <args...>` from
the repo root.
"""

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from signal_scheduler.paths import REPO_ROOT

TOOL_TIMEOUT_S = 60.0
ENV_FILE = ".env"
# A console program started from the windowless daemon would flash a window on Windows.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ToolCliError(RuntimeError):
    """The tool's CLI couldn't be started or ran past the timeout; the message says why."""


@dataclass(frozen=True)
class ToolResult:
    """What one tool command did: its exit code and its output, as text."""

    returncode: int
    stdout: str
    stderr: str

    @property
    def is_ok(self) -> bool:
        """True when the command exited 0."""
        return self.returncode == 0


class ToolRunner(Protocol):
    """(tool name, its arguments, optional timeout in seconds) -> what it did. Tests pass
    fake tool CLIs."""

    def __call__(self, tool: str, args: list[str], timeout: float | None = None) -> ToolResult: ...


def uv_run_argv(folder: str, argv: list[str], repo_root: Path = REPO_ROOT) -> list[str]:
    """`uv run [--env-file .env] --project tools/<folder> --frozen --no-sync <argv>`, to run
    from the repo root (the pattern in tools/rcs rcs_tool/fast/cli_runner.py).

    `--env-file` is added only when the repo-root `.env` exists: uv refuses a missing one,
    and the tools also work from user environment variables.
    """
    env_file = ["--env-file", ENV_FILE] if (repo_root / ENV_FILE).is_file() else []
    project = f"tools/{folder}"
    return ["uv", "run", *env_file, "--project", project, "--frozen", "--no-sync", *argv]


def tool_argv(tool: str, args: list[str]) -> list[str]:
    """The command line that runs `tool`'s CLI with `args` through its own uv project."""
    return uv_run_argv(tool, [tool, *args])


def run_tool(tool: str, args: list[str], timeout: float | None = None) -> ToolResult:
    """Run one tool command to the end.

    Args:
        tool: The tool's folder and command name ("brief", "sleepmode"...).
        args: Its arguments.
        timeout: Seconds to wait; TOOL_TIMEOUT_S when None.

    Raises:
        ToolCliError: It couldn't be started (no uv) or took over TOOL_TIMEOUT_S.
    """
    try:
        done = subprocess.run(
            tool_argv(tool, args),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout or TOOL_TIMEOUT_S,
            env={**os.environ, "PYTHONUTF8": "1"},
            cwd=REPO_ROOT,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise ToolCliError(f"{tool} took over {timeout or TOOL_TIMEOUT_S:g} s") from error
    except OSError as error:
        raise ToolCliError(f"couldn't start {tool}: {error}") from error
    return ToolResult(done.returncode, done.stdout, done.stderr)
