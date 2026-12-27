"""Sends the owner's job emails (tools/job-notices) before and after a run, as run.ps1 does."""

import subprocess
from collections.abc import Callable
from pathlib import Path

TIMEOUT_S = 6 * 60
ARGV = ["uv", "run", "--project", "tools/job-notices", "--frozen", "--no-dev", "job-notices"]


def send_notices(repo_root: Path, env: dict[str, str], write_log: Callable[[str], None]) -> None:
    """Run job-notices once and log what it printed.

    Never raises: a failure is logged (the tool also puts it in the brief), so emails can't
    affect the run.
    """
    try:
        done = subprocess.run(
            ARGV, cwd=repo_root, env=env, stdin=subprocess.DEVNULL, capture_output=True,
            encoding="utf-8", errors="replace", timeout=TIMEOUT_S,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError) as err:
        write_log(f"job-notices failed: {type(err).__name__}")
        return
    write_log(f"job-notices exited {done.returncode}")
    for line in (done.stdout + done.stderr).splitlines():
        write_log(f"job-notices: {line}")
