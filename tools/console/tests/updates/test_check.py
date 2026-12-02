"""The update check: each state it reports, and that it never touches the tree or index."""

from pathlib import Path

import pytest
from fakes.git_repos import Repos, commit_file, git

from signal_console.updates.check import run_check
from signal_console.updates.gitops import Git


def _snapshot(clone: Path) -> tuple[bytes, str]:
    # What a check must leave alone: the index file byte for byte (read before any git
    # command here can refresh it), then the working tree's status.
    index = (clone / ".git" / "index").read_bytes()
    return index, git(clone, "--no-optional-locks", "status", "--porcelain")


def _dirty_unrelated(repos: Repos) -> None:
    repos.publish("tools/mail/new.py", "print('new')\n")
    (repos.clone / "notes.txt").write_text("mine\n", encoding="utf-8")
    (repos.clone / "README.md").write_text("Signal, my copy\n", encoding="utf-8")


def _dirty_clash(repos: Repos) -> None:
    repos.publish("tools/mail/config.toml", "a = 2\n")
    (repos.clone / "tools/mail/config.toml").write_text("a = 3\n", encoding="utf-8")


def _on_branch(repos: Repos) -> None:
    git(repos.clone, "checkout", "-q", "-b", "mine")


@pytest.mark.parametrize(
    ("arrange", "state", "behind", "conflicts"),
    [
        (lambda repos: None, "up_to_date", 0, []),
        (_dirty_unrelated, "available", 1, []),
        (_dirty_clash, "needs_claude", 1, ["tools/mail/config.toml"]),
        (_on_branch, "blocked", None, None),
    ],
)
def test_check_reports_state_without_touching_the_checkout(
    repos: Repos, arrange, state, behind, conflicts
) -> None:
    arrange(repos)
    before = _snapshot(repos.clone)
    result = run_check(Git(repos.clone), repos.upstream_url)
    assert result["state"] == state
    if behind is not None:
        assert (result["behind"], result["conflicts"]) == (behind, conflicts)
    assert _snapshot(repos.clone) == before
    assert git(repos.clone, "remote", "get-url", "origin") == repos.upstream_url


def test_check_refuses_an_upstream_remote_pointing_elsewhere(repos: Repos, tmp_path: Path) -> None:
    git(repos.clone, "remote", "add", "upstream", str(tmp_path / "someone-else.git"))
    commit_file(repos.clone, "x.txt", "x\n")
    result = run_check(Git(repos.clone), repos.upstream_url)
    assert result["state"] == "blocked"
    assert git(repos.clone, "remote", "get-url", "upstream") == str(tmp_path / "someone-else.git")
