"""Runs a Signal tool's CLI for the fast path: argv only, from the repo root, 15 s.

`tool_argv("sleepmode", ["sleep"])` builds
`uv run [--env-file .env] --project tools/sleepmode --frozen --no-sync sleepmode sleep`,
as rcs's fast path does. `--env-file` is added only when the repo-root `.env`
exists, because uv refuses a missing one. `run_tool_cli(argv)` runs it with no
shell and no console window and returns stdout, or raises FastCommandError with
fixed wording. stderr never reaches what is spoken.
"""

import os
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from audiohub.config import REPO_ROOT

CLI_TIMEOUT_S = 15.0
ENV_FILE = ".env"
TIMED_OUT = "it timed out."
FAILED_TO_START = "the command couldn't start."
FAILED = "the command failed."
# No console window flashes up for the child (0 off Windows, where it doesn't exist).
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

# What the fast path calls: argv in, stdout out (or FastCommandError). Tests pass a fake.
CliRunner = Callable[[Sequence[str]], str]


class FastCommandError(Exception):
    """A CLI failed. `reason` is fixed wording, never the CLI's own output."""

    def __init__(self, reason: str) -> None:
        """Args: reason: one of TIMED_OUT, FAILED_TO_START or FAILED."""
        super().__init__(reason)
        self.reason = reason


def tool_argv(tool: str, args: Sequence[str], repo_root: Path = REPO_ROOT) -> list[str]:
    """The uv command line for `tools/<tool>`'s CLI (named like the tool) with `args`."""
    env_file = ["--env-file", ENV_FILE] if (repo_root / ENV_FILE).is_file() else []
    project = ["--project", f"tools/{tool}", "--frozen", "--no-sync"]
    return ["uv", "run", *env_file, *project, tool, *args]


def run_tool_cli(argv: Sequence[str]) -> str:
    """Run `argv` from the repo root and return its stdout.

    Raises:
        FastCommandError: It couldn't start (a bad argv item too), exited non-zero or took
            over CLI_TIMEOUT_S.
    """
    # The hub runs inside audiohub's venv; the child picks its own project's.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        done = subprocess.run(
            list(argv),
            cwd=REPO_ROOT,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=CLI_TIMEOUT_S,
            creationflags=NO_WINDOW,
            check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise FastCommandError(TIMED_OUT) from error
    except (OSError, ValueError) as error:  # ValueError: a NUL in an argv item
        raise FastCommandError(FAILED_TO_START) from error
    if done.returncode != 0:
        raise FastCommandError(FAILED)
    return done.stdout
