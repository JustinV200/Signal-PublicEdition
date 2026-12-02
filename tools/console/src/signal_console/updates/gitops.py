"""A thin git runner for the updates package: one git command, captured, with a timeout.

Every git call in check, apply and undo goes through Git, so each has the same
environment (no credential prompts) and the same error shape (GitError).
"""

import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

# Long enough for a fetch on a slow link (spec 7.2), short enough that a hang is reported.
GIT_TIMEOUT_S = 60.0
# How many characters of a sha the user sees.
SHORT_SHA_CHARS = 7
# Used only with `-c` on the commits the update itself makes, never written to git config.
FALLBACK_IDENTITY = ("Signal update", "signal-update@localhost")
# A public repo needs no sign-in, so a prompt would only mean something is wrong: fail instead.
# GIT_OPTIONAL_LOCKS=0: `git status` doesn't refresh and rewrite .git/index, so a check
# leaves the index byte for byte as it was (spec 7.2).
_GIT_ENV = {"GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_OPTIONAL_LOCKS": "0"}


class GitError(RuntimeError):
    """A git command failed, timed out, or git isn't installed."""


class GitMissing(GitError):
    """git isn't installed or isn't on PATH."""


class Git:
    """Runs git in one repo folder."""

    def __init__(self, repo_root: Path, timeout_s: float = GIT_TIMEOUT_S) -> None:
        """
        Args:
            repo_root: The checkout git runs in.
            timeout_s: How long one command may take before GitError.
        """
        self.repo_root = repo_root
        self._timeout_s = timeout_s

    def run(
        self, *args: str, env: Mapping[str, str] | None = None
    ) -> subprocess.CompletedProcess[str]:
        """Run `git <args>` and return its result, whatever the exit code.

        Args:
            args: git's arguments.
            env: Extra environment variables for this one command (e.g. GIT_INDEX_FILE).

        Raises:
            GitMissing: git isn't installed.
            GitError: The command ran past the timeout.
        """
        try:
            return subprocess.run(
                ["git", *args],
                cwd=self.repo_root,
                env={**os.environ, **_GIT_ENV, **(env or {})},
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self._timeout_s,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except FileNotFoundError as error:
            raise GitMissing("Git isn't installed or isn't on PATH") from error
        except subprocess.TimeoutExpired as error:
            raise GitError(f"git {args[0]} took longer than {self._timeout_s:.0f} s") from error

    def out(self, *args: str, env: Mapping[str, str] | None = None) -> str:
        """`git <args>`'s stdout, stripped. Raises GitError (git's words) on a non-zero exit."""
        result = self.run(*args, env=env)
        if result.returncode != 0:
            words = (result.stderr or result.stdout).strip().splitlines()
            # The subcommand's name, past any leading `-c key=value` pairs.
            name = next((arg for arg in args if not arg.startswith("-") and "=" not in arg), "")
            raise GitError(f"git {name} failed: {words[-1] if words else result.returncode}")
        return result.stdout.strip()

    def succeeds(self, *args: str) -> bool:
        """True when `git <args>` exits 0."""
        return self.run(*args).returncode == 0

    def identity_flags(self) -> list[str]:
        """`-c user.name=... -c user.email=...` when no identity is configured, else nothing.

        Only for the update's own commits: the user's git config is never written.
        """
        if self.out_or_empty("config", "user.name") and self.out_or_empty("config", "user.email"):
            return []
        name, email = FALLBACK_IDENTITY
        return ["-c", f"user.name={name}", "-c", f"user.email={email}"]

    def out_or_empty(self, *args: str) -> str:
        """`git <args>`'s stdout, or "" when it exits non-zero (e.g. an unset config key)."""
        result = self.run(*args)
        return result.stdout.strip() if result.returncode == 0 else ""

    def is_dirty(self) -> bool:
        """True when the working tree has tracked changes or untracked files not ignored."""
        return bool(self.out("status", "--porcelain"))

    def head(self) -> str:
        """The full sha of HEAD."""
        return self.out("rev-parse", "HEAD")

    def changed_paths(self, old: str, new: str) -> list[str]:
        """Repo-relative paths (forward slashes) that differ between two commits."""
        return [line for line in self.out("diff", "--name-only", old, new).splitlines() if line]
