"""land_worktree: rebase and fast-forward, and a conflict aborted and reported."""

from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.repos.worktrees import LANDED, NEEDS_YOU, create_worktree, land_worktree


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


def test_land_rebases_and_fast_forwards_main(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "job", (tmp_path,)).path
    work = commit_file(worktree, "feature.txt", "new\n")
    main_moved = commit_file(repo, "other.txt", "meanwhile\n")

    result = land_worktree(str(worktree), (tmp_path,))

    assert result.status == LANDED
    head = git(repo, "rev-parse", "HEAD")
    assert head == git(worktree, "rev-parse", "HEAD")
    # Rebased: the manager's commit now sits on top of main's, so history stays linear.
    assert git(repo, "rev-parse", "HEAD~1") == main_moved
    assert head != work
    assert (repo / "feature.txt").exists()


def test_conflict_is_aborted_and_reported_with_its_files(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "job", (tmp_path,)).path
    work = commit_file(worktree, "README.md", "manager's version\n")
    main_head = commit_file(repo, "README.md", "owner's version\n")

    result = land_worktree(str(worktree), (tmp_path,))

    assert (result.status, result.files) == (NEEDS_YOU, ["README.md"])
    # Aborted cleanly: both sides are where they were, and no rebase is left in progress.
    assert git(worktree, "rev-parse", "HEAD") == work
    assert git(repo, "rev-parse", "HEAD") == main_head
    assert git(worktree, "status", "--porcelain") == ""
