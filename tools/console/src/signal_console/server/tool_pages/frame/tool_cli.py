"""Run a tool's own command line for a provider, with a time limit and its output as text.

Tools stay standalone: the console runs `uv run --project tools/<name> --frozen --no-sync
<command> ...` (plan D19) rather than importing the tool. The argument list is never a
shell string.
"""

import asyncio
import contextlib
import os
import signal
from dataclasses import dataclass
from pathlib import Path

from signal_console.launch import clean_env
from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.frame.contract import ToolReadError
from signal_console.setup_cli import low_priority

TOOL_CLI_TIMEOUT_S = 20.0
NO_SYNC_FLAG = "--no-sync"
# Unbuffered UTF-8 output, so it decodes the same everywhere (as the setup runner does).
_CHILD_ENV = {"PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}


@dataclass(frozen=True)
class CliResult:
    """A finished command: its exit code and decoded output."""

    code: int
    stdout: str
    stderr: str


def tool_argv(project: str, command: str, *args: str) -> list[str]:
    """The argv that runs `command` from `tools/<project>`'s own environment.

    Args:
        project: The tool's folder name under tools/.
        command: The tool's console script.
        args: Its arguments.
    """
    folder = str(REPO_ROOT / "tools" / project)
    return ["uv", "run", "--project", folder, "--frozen", NO_SYNC_FLAG, command, *args]


def last_line(text: str) -> str:
    """The last non-empty line of `text`, or "" when there is none."""
    return next((line.strip() for line in reversed(text.splitlines()) if line.strip()), "")


def _label(argv: list[str]) -> str:
    """The command as the owner knows it: what follows `--no-sync`, else the program."""
    after = argv[argv.index(NO_SYNC_FLAG) + 1 :] if NO_SYNC_FLAG in argv else argv[:1]
    return " ".join(after[:2])


async def run_tool_cli(
    argv: list[str],
    cwd: Path = REPO_ROOT,
    timeout_s: float = TOOL_CLI_TIMEOUT_S,
    is_background: bool = False,
    stdin_text: str | None = None,
    ends_group: bool = False,
) -> CliResult:
    """Run `argv` to the end and return what it printed.

    Args:
        argv: The program and its arguments.
        cwd: Where it runs.
        timeout_s: How long to wait before killing it.
        is_background: Nobody waits on it: run it at below-normal priority.
        stdin_text: Sent to the command's stdin (UTF-8); None gives it no stdin.
        ends_group: Off Windows, start it in its own session and, on a timeout or cancel,
            kill that whole process group: killing `uv` alone leaves the tool and its
            windows running. Windows is unchanged (only the started process is killed).

    Raises:
        ToolReadError: uv isn't installed, or the command didn't answer in time.
    """
    argv, extra = low_priority(argv, is_background)
    is_group = ends_group and os.name != "nt"
    if is_group:
        extra = {**extra, "start_new_session": True}
    try:
        process = await asyncio.create_subprocess_exec(
            *argv,
            **extra,
            cwd=cwd,
            env={**clean_env(os.environ), **_CHILD_ENV},
            stdin=asyncio.subprocess.DEVNULL if stdin_text is None else asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError as error:
        raise ToolReadError(f"{argv[0]} isn't installed") from error
    try:
        sent = None if stdin_text is None else stdin_text.encode("utf-8")
        out, err = await asyncio.wait_for(process.communicate(sent), timeout_s)
    except TimeoutError as error:
        _kill(process, is_group)
        await process.wait()
        raise ToolReadError(f"{_label(argv)} didn't answer in {timeout_s:.0f} s") from error
    except asyncio.CancelledError:
        # Shutdown cancels a background run: don't leave the process behind.
        _kill(process, is_group)
        await process.wait()
        raise
    return CliResult(
        process.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace")
    )


def _kill(process: asyncio.subprocess.Process, is_group: bool) -> None:
    """Kill the process, or with `is_group` the whole group it leads."""
    with contextlib.suppress(ProcessLookupError):  # it may have just exited
        if is_group:
            os.killpg(process.pid, signal.SIGKILL)
        else:
            process.kill()
