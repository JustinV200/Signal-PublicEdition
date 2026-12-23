"""run_git: runs one git command for the worktree code and returns its output, or WorktreeError.

Every worktree, land and remove step goes through here, so the git command
line, the timeout and the no-prompt environment are set in one place.
"""

import os
import subprocess
from pathlib import Path

GIT_TIMEOUT_S = 120.0
# A fetch that needs credentials fails at once instead of waiting on a prompt nobody sees.
_NO_PROMPT_ENV = {"GIT_TERMINAL_PROMPT": "0"}


class WorktreeError(RuntimeError):
    """A worktree can't be created, landed or removed, with the reason (git's own words if any)."""


def run_git(folder: Path, *args: str) -> str:
    """Run `git -C folder args...` and return its stdout, stripped.

    Args:
        folder: The checkout or worktree to run in.
        *args: The git subcommand and its arguments.

    Returns:
        stdout without surrounding whitespace.

    Raises:
        WorktreeError: git exits non-zero, can't be started or times out.
    """
    completed = git_result(folder, *args)
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip()
        raise WorktreeError(f"git {args[0]} failed in {folder}: {detail}")
    return completed.stdout.strip()


def git_succeeds(folder: Path, *args: str) -> bool:
    """Run a git command used as a yes/no question (exit 0 means yes).

    Raises:
        WorktreeError: git can't be started or times out.
    """
    return git_result(folder, *args).returncode == 0


def git_result(
    folder: Path, *args: str, stdin: str | None = None
) -> subprocess.CompletedProcess[str]:
    """Run `git -C folder args...` and return the finished process, whatever its exit code.

    Args:
        folder: The checkout or worktree to run in.
        *args: The git subcommand and its arguments.
        stdin: Text fed to git's standard input (long path lists), or None for none.

    Raises:
        WorktreeError: git can't be started or times out.
    """
    try:
        return subprocess.run(
            ["git", "-C", str(folder), *args],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=GIT_TIMEOUT_S,
            env={**os.environ, **_NO_PROMPT_ENV},
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise WorktreeError(f"git {args[0]} couldn't run in {folder}: {error}") from error
