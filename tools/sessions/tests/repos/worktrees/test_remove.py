"""remove_worktree: deletes only a clean, merged manager worktree, and refuses anything else."""

from collections.abc import Callable
from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo

from claude_sessions.repos.worktrees import (
    NewWorktree,
    WorktreeError,
    create_worktree,
    remove_worktree,
)


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


def _dirty(repo: Path, worktree: NewWorktree) -> None:
    (worktree.path / "scratch.txt").write_text("unsaved\n", encoding="utf-8")


def _unmerged(repo: Path, worktree: NewWorktree) -> None:
    commit_file(worktree.path, "feature.txt", "not landed\n")


def _landed_but_main_checkout_elsewhere(repo: Path, worktree: NewWorktree) -> None:
    # Merged into main, but the main checkout's HEAD lacks it (`git branch -d` refused this).
    commit_file(worktree.path, "feature.txt", "landed\n")
    git(repo, "merge", "-q", "--ff-only", worktree.branch)
    git(repo, "switch", "-q", "-c", "other", "HEAD~1")


@pytest.mark.parametrize(
    ("change", "is_removed"),
    [
        (None, True),
        (_landed_but_main_checkout_elsewhere, True),
        (_dirty, False),
        (_unmerged, False),
    ],
    ids=["clean-merged", "merged-main-checkout-elsewhere", "dirty", "unmerged"],
)
def test_remove_keeps_dirty_or_unmerged_and_deletes_clean_merged(
    tmp_path: Path, change: Callable[[Path, NewWorktree], None] | None, is_removed: bool
) -> None:
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "job", (tmp_path,))
    if change is not None:
        change(repo, worktree)

    result = remove_worktree(str(worktree.path), (tmp_path,))

    assert result.is_removed is is_removed
    assert worktree.path.exists() is not is_removed
    has_branch = git(repo, "branch", "--list", worktree.branch) != ""
    assert has_branch is not is_removed


# Each builds a path that a hand-edited agents.json might hold; none may be deleted.
UNSAFE_PATHS: dict[str, Callable[[Path, Path], str]] = {
    "the repo itself": lambda root, repo: str(repo),
    "a repo root": lambda root, repo: str(root),
    "outside the roots": lambda root, repo: str(_folder(root.parent / "outside")),
    "relative": lambda root, repo: ".signal-worktrees/Demo/job",
    "missing": lambda root, repo: str(root / ".signal-worktrees" / "Demo" / "gone"),
    "plain folder in the layout": lambda root, repo: str(
        _folder(root / ".signal-worktrees" / "Demo" / "plain")
    ),
    "worktree not on an mgr/ branch": lambda root, repo: _feature_worktree(root, repo),
}


def _folder(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    (path / "keep.txt").write_text("keep\n", encoding="utf-8")
    return path


def _feature_worktree(root: Path, repo: Path) -> str:
    path = root / ".signal-worktrees" / "Demo" / "feature"
    git(repo, "worktree", "add", "-q", "-b", "feature", str(path))
    return str(path)


@pytest.mark.parametrize("make_path", UNSAFE_PATHS.values(), ids=UNSAFE_PATHS.keys())
def test_remove_refuses_paths_it_did_not_create(
    tmp_path: Path, make_path: Callable[[Path, Path], str]
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    repo = make_repo(root)
    path_text = make_path(root, repo)
    existed = Path(path_text).is_absolute() and Path(path_text).exists()

    with pytest.raises(WorktreeError):
        remove_worktree(path_text, (root,))

    if existed:
        assert any(Path(path_text).iterdir())
    assert (repo / "README.md").exists()
