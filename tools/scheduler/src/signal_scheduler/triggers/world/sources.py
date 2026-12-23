"""Sources: everything an outside check may reach, so tests pass fakes for all of it.

The live sources run Signal tools' CLIs through `run_tool`, `gh` (a system CLI, not a
Signal tool, run by name with an argv and no shell), allowed commands (already launch
argvs from commands.launch_argv) and the guarded web fetcher. Children never get the
scheduler's write token.
"""

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from functools import cache
from pathlib import Path

from signal_scheduler.client import NO_WINDOW, ToolCliError, ToolResult, ToolRunner, run_tool
from signal_scheduler.commands import child_env
from signal_scheduler.paths import REPO_ROOT, STATE_DIR
from signal_scheduler.triggers.world.web import WebNet, live_web_net

CHILD_TIMEOUT_S = 60.0

# An argv -> what it did.
ArgvRunner = Callable[[list[str]], ToolResult]


@dataclass(frozen=True)
class Sources:
    """What one round of outside checks works with.

    Attributes:
        now: The check's time (aware).
        run_tool: Runs a Signal tool's CLI (mail, rcs, calendar).
        run_gh: Runs `gh` with these arguments.
        run_command: Runs an allowed command's launch argv (threshold triggers).
        web: The guarded web fetcher's network parts.
        state_dir: The scheduler's .state (the allowed commands' approval).
        config_file: The config holding `[commands]`; None means the default.
        roots: The folders a file trigger may watch; None means home and the repo.
    """

    now: datetime
    run_tool: ToolRunner
    run_gh: ArgvRunner
    run_command: ArgvRunner
    web: WebNet
    state_dir: Path = STATE_DIR
    config_file: Path | None = None
    roots: tuple[Path, ...] | None = None


def live_sources(now: datetime) -> Sources:
    """The real sources, for the daemon."""
    return Sources(now, run_tool, run_gh, run_argv, live_web_net())


def run_gh(args: list[str]) -> ToolResult:
    """Run `gh` with `args` (see run_argv for errors).

    Raises:
        ToolCliError: `gh` isn't installed, or see run_argv.
    """
    return run_argv([_gh_path(), *args])


@cache
def _gh_path() -> str:
    """The absolute path to `gh`, found once, so a bare-name search of the daemon's
    folder can't pick another program."""
    found = shutil.which("gh")
    if found is None:
        raise ToolCliError("gh isn't installed or isn't on PATH, so GitHub triggers can't check")
    return found


def run_argv(argv: list[str]) -> ToolResult:
    """Run one argv from the repo root, no shell, and capture its output.

    Raises:
        ToolCliError: It couldn't start or took over CHILD_TIMEOUT_S.
    """
    try:
        done = subprocess.run(  # noqa: S603 - an argv, no shell
            argv,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=CHILD_TIMEOUT_S,
            env={**child_env(), "PYTHONUTF8": "1"},
            cwd=REPO_ROOT,
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired as error:
        raise ToolCliError(f"{argv[0]} took over {CHILD_TIMEOUT_S:g} s") from error
    except OSError as error:
        raise ToolCliError(f"couldn't start {argv[0]}: {error}") from error
    return ToolResult(done.returncode, done.stdout, done.stderr)
