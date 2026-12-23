"""Temp git repos for the worktree tests: an isolated git setup, a repo with an origin, commits.

Tests never touch this repo or the owner's git config: isolate_git points git
at an empty global config, so signing, hooks or aliases there can't change
what a test sees.
"""

import subprocess
from pathlib import Path

import pytest

GIT_IDENTITY = {
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}
DEFAULT_BRANCH = "main"


def isolate_git(monkeypatch: pytest.MonkeyPatch, folder: Path) -> None:
    """Point git at an empty global config and no system config, with a test identity."""
    global_config = folder / "gitconfig"
    global_config.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(global_config))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    for name, value in GIT_IDENTITY.items():
        monkeypatch.setenv(name, value)


def git(folder: Path, *args: str) -> str:
    """Run git in folder and return stdout, stripped; fail the test on a non-zero exit."""
    completed = subprocess.run(
        ["git", "-C", str(folder), *args], capture_output=True, text=True, check=False
    )
    assert completed.returncode == 0, f"git {args} failed: {completed.stderr}"
    return completed.stdout.strip()


def commit_file(folder: Path, name: str, text: str) -> str:
    """Write a file, commit it, and return the new commit id."""
    (folder / name).write_text(text, encoding="utf-8")
    git(folder, "add", name)
    git(folder, "commit", "-q", "-m", f"Change {name}")
    return git(folder, "rev-parse", "HEAD")


def make_repo(parent: Path, name: str = "Demo") -> Path:
    """A repo on main with one commit, a bare origin beside it, and origin/HEAD set.

    Returns:
        The repo's checkout folder, fully resolved.
    """
    repo = parent / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", DEFAULT_BRANCH)
    # Claude Code's local files are gitignored in real repos, so copies of them aren't "dirty".
    (repo / ".gitignore").write_text("CLAUDE.local.md\n.claude/settings.local.json\n")
    git(repo, "add", ".gitignore")
    commit_file(repo, "README.md", "hello\n")
    origin = parent / f"{name}-origin.git"
    git(parent, "clone", "-q", "--bare", str(repo), str(origin))
    git(repo, "remote", "add", "origin", str(origin))
    git(repo, "fetch", "-q", "origin")
    git(repo, "remote", "set-head", "origin", DEFAULT_BRANCH)
    return repo.resolve()
