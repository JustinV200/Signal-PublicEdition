"""Scratch worktrees (plan D11): land refuses them, remove deletes them even unmerged."""

import argparse
import dataclasses
from pathlib import Path

import pytest
from support.git_repos import commit_file, git, isolate_git, make_repo
from support.records import make_record

from claude_sessions.cli.land_command import run_land
from claude_sessions.config import Settings, agents_file
from claude_sessions.daemon.session import SessionStore
from claude_sessions.repos.worktrees import (
    NEEDS_YOU,
    WorktreeError,
    create_worktree,
    land_worktree,
    remove_worktree,
)


@pytest.fixture(autouse=True)
def _git(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    isolate_git(monkeypatch, tmp_path)


def test_land_refuses_a_scratch_worktree_with_a_reason(tmp_path: Path) -> None:
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "draft", (tmp_path,), scratch=True)
    commit_file(worktree.path, "draft.txt", "x\n")
    main_head = git(repo, "rev-parse", "HEAD")

    result = land_worktree(str(worktree.path), (tmp_path,))

    assert worktree.branch.startswith("scratch/")
    assert result.status == NEEDS_YOU
    assert "scratch" in result.reason
    assert git(repo, "rev-parse", "HEAD") == main_head


def test_sessions_land_refuses_a_scratch_record_even_on_an_mgr_branch(tmp_path: Path) -> None:
    # An agent could rename its branch away from scratch/; the record's flag still counts.
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "draft", (tmp_path,))
    commit_file(worktree.path, "draft.txt", "x\n")
    main_head = git(repo, "rev-parse", "HEAD")
    state_dir = tmp_path / ".state"
    record = dataclasses.replace(make_record(1), worktree=str(worktree.path), scratch=True)
    SessionStore(agents_file(state_dir)).save([record])
    # A later daemon's key: the land command only reads, so it must not copy the file.
    text = agents_file(state_dir).read_text(encoding="utf-8")
    agents_file(state_dir).write_text('{"from_later":1,' + text[1:], encoding="utf-8")
    settings = Settings(state_dir=state_dir, repo_roots=(tmp_path,))

    with pytest.raises(WorktreeError, match="scratch"):
        run_land(argparse.Namespace(agent_id=record.id), settings)

    assert [path.name for path in state_dir.iterdir()] == ["agents.json"]
    assert worktree.branch.startswith("mgr/")
    assert git(repo, "rev-parse", "HEAD") == main_head


@pytest.mark.parametrize(
    ("is_scratch", "record_scratch", "is_removed"),
    [(True, True, True), (False, False, False), (False, True, False), (True, False, False)],
    ids=["scratch", "normal", "record-says-scratch-but-mgr-branch", "renamed-to-scratch"],
)
def test_remove_deletes_unmerged_scratch_but_keeps_unmerged_normal(
    tmp_path: Path, is_scratch: bool, record_scratch: bool, is_removed: bool
) -> None:
    # The flag comes from the record and the branch must agree: an agent can rename its branch.
    repo = make_repo(tmp_path)
    worktree = create_worktree(str(repo), "job", (tmp_path,), scratch=is_scratch)
    commit_file(worktree.path, "feature.txt", "not landed\n")
    if is_scratch:
        # Scratch goes even with uncommitted files.
        (worktree.path / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")

    result = remove_worktree(str(worktree.path), (tmp_path,), scratch=record_scratch)

    assert result.is_removed is is_removed
    assert worktree.path.exists() is not is_removed
    assert (git(repo, "branch", "--list", worktree.branch) == "") is is_removed
