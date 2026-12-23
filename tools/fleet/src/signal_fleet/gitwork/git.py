"""Running git for the move: no hooks, no prompts, no window, and a neutral fixed author."""

import atexit
import functools
import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path

from signal_fleet.errors import FleetError

TIMEOUT_S = 1800  # a first bundle of a big repository takes a while
# Variables a caller's shell (or a hook) may set that would point git somewhere else.
_REDIRECTS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_COMMON_DIR",
    "GIT_NAMESPACE",
)
# Both dates are fixed so that snapshotting the same files twice gives the same commit.
_DATE = "2000-01-01T00:00:00+00:00"
_IDENTITY = {
    "GIT_AUTHOR_NAME": "fleet",
    "GIT_AUTHOR_EMAIL": "fleet@localhost",
    "GIT_AUTHOR_DATE": _DATE,
    "GIT_COMMITTER_NAME": "fleet",
    "GIT_COMMITTER_EMAIL": "fleet@localhost",
    "GIT_COMMITTER_DATE": _DATE,
}


class GitError(FleetError):
    """A git command failed; the message names it and git's own first words."""


@functools.cache
def _no_hooks() -> str:
    folder = tempfile.mkdtemp(prefix="fleet-hooks-")
    atexit.register(shutil.rmtree, folder, True)
    return folder


def run_git(
    repo: Path,
    *args: str,
    env: Mapping[str, str] | None = None,
    stdin: bytes | None = None,
    ok: Sequence[int] = (0,),
) -> tuple[int, bytes]:
    """Run `git -C repo args`; returns the exit code and stdout.

    Args:
        env: Variables added to the environment (GIT_INDEX_FILE).
        ok: The exit codes that aren't errors.

    Raises:
        GitError: any other exit code, or git is missing or hung.
    """
    full = {name: value for name, value in os.environ.items() if name not in _REDIRECTS}
    full.update(_IDENTITY, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0", **(env or {}))
    settings = (
        f"core.hooksPath={_no_hooks()}",
        "core.fsmonitor=false",
        "core.safecrlf=false",
        "core.longpaths=true",
        "gc.auto=0",
    )
    argv = ["git", "-C", str(repo)]
    for setting in settings:
        argv += ["-c", setting]
    feed = {"stdin": subprocess.DEVNULL} if stdin is None else {"input": stdin}
    try:
        done = subprocess.run(
            [*argv, *args],
            **feed,
            env=full,
            capture_output=True,
            timeout=TIMEOUT_S,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError(f"git {args[0]} in {repo} didn't run: {type(error).__name__}") from None
    if done.returncode not in ok:
        words = done.stderr.decode("utf-8", "replace").strip().splitlines()
        first = words[0] if words else f"exit {done.returncode}"
        raise GitError(f"git {args[0]} in {repo} failed: {first}")
    return done.returncode, done.stdout


def git_text(repo: Path, *args: str, **options) -> str:
    """The command's output without the last newline."""
    return run_git(repo, *args, **options)[1].decode("utf-8", "surrogateescape").rstrip("\r\n")


def git_names(repo: Path, *args: str, **options) -> list[str]:
    """The output of a command run with `-z`, split at the NULs."""
    out = run_git(repo, *args, **options)[1].decode("utf-8", "surrogateescape")
    return [name for name in out.split("\0") if name]


def commit_of(repo: Path, ref: str) -> str | None:
    """The commit `ref` names, or None when there is none."""
    code, out = run_git(repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", ok=(0, 1))
    return out.decode("ascii").strip() if code == 0 else None


def is_ancestor(repo: Path, commit: str, of: str) -> bool:
    """Whether `of` holds `commit` in its history (or is it)."""
    return run_git(repo, "merge-base", "--is-ancestor", commit, of, ok=(0, 1))[0] == 0


def git_path(repo: Path, name: str) -> Path:
    """Where the checkout keeps `name` inside its git folder ("index", "info/exclude")."""
    return repo / git_text(repo, "rev-parse", "--git-path", name)
