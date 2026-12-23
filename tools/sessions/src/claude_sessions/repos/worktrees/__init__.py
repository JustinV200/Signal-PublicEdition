"""Public API of claude_sessions.repos.worktrees: manager worktrees (create, land, remove, work)."""

from claude_sessions.repos.worktrees.create import NewWorktree, create_worktree
from claude_sessions.repos.worktrees.git import WorktreeError, git_result, run_git
from claude_sessions.repos.worktrees.land import LANDED, NEEDS_YOU, LandResult, land_worktree
from claude_sessions.repos.worktrees.layout import (
    PRIVATE_SLUG_PREFIX,
    WORKTREES_DIR_NAME,
    default_branch,
    is_private_folder,
)
from claude_sessions.repos.worktrees.remove import RemoveResult, remove_worktree
from claude_sessions.repos.worktrees.work import WorktreeWork, worktree_work

__all__ = [
    "LANDED",
    "NEEDS_YOU",
    "PRIVATE_SLUG_PREFIX",
    "WORKTREES_DIR_NAME",
    "LandResult",
    "NewWorktree",
    "RemoveResult",
    "WorktreeError",
    "WorktreeWork",
    "create_worktree",
    "default_branch",
    "git_result",
    "is_private_folder",
    "land_worktree",
    "remove_worktree",
    "run_git",
    "worktree_work",
]
