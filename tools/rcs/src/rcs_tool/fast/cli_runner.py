"""Runs another Signal tool's CLI for the fast path: argv only, from the repo root, 15 s.

`tool_argv("audiohub", ["music", "pause"])` builds
`uv run [--env-file .env] --project tools/audiohub --frozen --no-sync audiohub music pause`.
`--env-file` is added only when the repo-root `.env` exists, because uv refuses a
missing one and the tools also work from user environment variables (audiohub's
README). `run_tool_cli(argv)` runs it with no shell and no console window and
returns stdout, or raises FastCommandError with a fixed reason. stderr is never
read into a reply.
"""

import os
import shutil
import subprocess
from collections.abc import Callable, Sequence
from pathlib import Path

from rcs_tool.config import NO_WINDOW, REPO_ROOT

CLI_TIMEOUT_S = 15.0
ENV_FILE = ".env"
TIMED_OUT = "it timed out."
FAILED_TO_START = "the command couldn't start."
FAILED = "the command failed."

# What the fast actions call: argv in, stdout out (or FastCommandError). Tests pass a fake.
CliRunner = Callable[[Sequence[str]], str]


class FastCommandError(Exception):
    """A CLI failed. `reason` is fixed wording, never the CLI's own output."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def tool_argv(tool: str, args: Sequence[str], repo_root: Path = REPO_ROOT) -> list[str]:
    """The uv command line for `tools/<tool>`'s CLI (named like the tool) with `args`."""
    env_file = ["--env-file", ENV_FILE] if (repo_root / ENV_FILE).is_file() else []
    return [
        "uv",
        "run",
        *env_file,
        "--project",
        f"tools/{tool}",
        "--frozen",
        "--no-sync",
        tool,
        *args,
    ]


def run_tool_cli(argv: Sequence[str]) -> str:
    """Run `argv` from the repo root and return its stdout.

    Raises:
        FastCommandError: It couldn't start (a bad argv item too), exited non-zero or took
            over CLI_TIMEOUT_S.
    """
    # The daemon runs inside rcs's venv; the child picks its own project's.
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env["PYTHONIOENCODING"] = "utf-8"
    argv = list(argv)
    # A systemd user unit's PATH may lack ~/.local/bin; `uv run` leaves its own path in UV.
    if argv[:1] == ["uv"] and shutil.which("uv") is None:
        argv[0] = env.get("UV", "uv")
    try:
        done = subprocess.run(
            argv,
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
