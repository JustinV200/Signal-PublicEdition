"""The one git runner for the code feature.

Hooks and fsmonitor are switched off on every call: a repo's own config (a cloned or shared
repo is untrusted) could otherwise make git run programs. The ext:: and fd:: transports are
refused too. Inherited GIT_* environment variables (GIT_DIR, GIT_WORK_TREE, GIT_CONFIG_*,
GIT_EXTERNAL_DIFF...) would redirect git, so none are passed on; only GIT_TERMINAL_PROMPT=0 and
the caller's `env` are set.
"""

import os
import subprocess
from collections.abc import Collection, Mapping, Sequence
from pathlib import Path

from signal_rooms.programs import program

NULL_HOOKS = os.devnull
GIT_TIMEOUT_S = 15
# The daemon runs under pythonw, with no console: without this every git call opens a window.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class GitError(RuntimeError):
    """A git call failed: not installed, timed out, or exited non-zero (message in words)."""


def git_command(repo: Path, args: Sequence[str]) -> list[str]:
    """The full `git` argument list for `args` in `repo`, with the safety options first.

    Raises:
        FileNotFoundError: git isn't on PATH.
    """
    return [
        program("git"),
        "-c",
        f"core.hooksPath={NULL_HOOKS}",
        "-c",
        "core.fsmonitor=false",
        "-c",
        "protocol.ext.allow=never",
        "-c",
        "protocol.fd.allow=never",
        "-C",
        str(repo),
        *args,
    ]


def git_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Our environment without any GIT_* variable, no terminal prompt, then `env`."""
    inherited = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    return {**inherited, "GIT_TERMINAL_PROMPT": "0", **(env or {})}


def run_git(
    repo: Path,
    args: Sequence[str],
    timeout_s: float = GIT_TIMEOUT_S,
    env: Mapping[str, str] | None = None,
    *,
    # Keyword-only: the fifth parameter, and only `git merge-tree` (exit 1 = conflicts) needs it.
    ok_codes: Collection[int] = (0,),
) -> str:
    """Run `git <args>` in `repo` and return stdout without its trailing newline.

    Args:
        repo: The folder git runs in (`-C`).
        args: The git arguments after the global options. No shell is involved.
        timeout_s: Seconds before the call is abandoned.
        env: Extra environment variables (for example GIT_INDEX_FILE).
        ok_codes: Exit codes that count as success (default only 0).

    Raises:
        GitError: Git isn't installed, the call timed out, or it exited with a code not in
            `ok_codes`.
    """
    full_env = git_env(env)
    try:
        done = subprocess.run(
            git_command(repo, args),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout_s,
            env=full_env,
            check=False,
            creationflags=NO_WINDOW,
        )
    except FileNotFoundError as error:
        raise GitError("git isn't installed (or isn't on PATH)") from error
    except subprocess.TimeoutExpired as error:
        raise GitError(f"git took longer than {timeout_s:g} s: {' '.join(args)}") from error
    if done.returncode not in ok_codes:
        lines = done.stderr.strip().splitlines()
        raise GitError(lines[-1] if lines else f"git exited with {done.returncode}")
    return done.stdout.removesuffix("\n").removesuffix("\r")
