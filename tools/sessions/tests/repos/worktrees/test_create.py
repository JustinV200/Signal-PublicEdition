"""create_worktree: layout, branch and the copied Claude local files."""

from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.repos.worktrees import create_worktree


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


def test_new_worktree_is_outside_the_checkout_and_gets_only_ignored_local_files(
    tmp_path: Path,
) -> None:
    repo = make_repo(tmp_path)
    (repo / "CLAUDE.local.md").write_text("local notes\n", encoding="utf-8")
    # This repo doesn't ignore settings.local.json, so a copy would leave the worktree dirty.
    commit_file(repo, ".gitignore", "CLAUDE.local.md\n")
    (repo / ".claude").mkdir()
    (repo / ".claude" / "settings.local.json").write_text("{}", encoding="utf-8")

    worktree = create_worktree(str(repo), "Fix login!", (tmp_path,))

    assert worktree.path.parent == tmp_path.resolve() / ".signal-worktrees" / "Demo"
    assert worktree.branch == f"mgr/{worktree.path.name}"
    assert worktree.path.name.startswith("fix-login-")
    assert git(worktree.path, "branch", "--show-current") == worktree.branch
    assert (worktree.path / "CLAUDE.local.md").read_text(encoding="utf-8") == "local notes\n"
    assert not (worktree.path / ".claude" / "settings.local.json").exists()
    assert git(worktree.path, "status", "--porcelain") == ""
    # Outside the checkout, so the main checkout's git status doesn't list it.
    assert str(worktree.path.name) not in git(repo, "status", "--porcelain")
