"""worktree_work: what a manager worktree holds that closing it would leave behind (read only).

Home's Close confirm shows it. Nothing here changes the worktree or its branch.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.worktrees.git import run_git
from claude_sessions.repos.worktrees.layout import default_branch, find_owned_worktree


@dataclass(frozen=True)
class WorktreeWork:
    """The unfinished work in a worktree.

    Attributes:
        branch: The worktree's branch.
        target: The default branch it lands on.
        is_dirty: Whether `git status --porcelain` printed anything.
        unlanded_commits: Commits on the branch that the target doesn't have.
    """

    branch: str
    target: str
    is_dirty: bool
    unlanded_commits: int


def worktree_work(worktree_text: str, roots: Iterable[Path]) -> WorktreeWork:
    """Look at a manager worktree: uncommitted changes and commits not yet landed.

    Args:
        worktree_text: The worktree path from the agent's record.
        roots: The configured repo roots.

    Returns:
        The branch, its target, and the two measures.

    Raises:
        WorktreeError: Not an owned worktree, missing, or git failed.
    """
    owned = find_owned_worktree(worktree_text, roots)
    target = default_branch(owned.repo)
    is_dirty = bool(run_git(owned.path, "status", "--porcelain"))
    count = run_git(owned.repo, "rev-list", "--count", f"{target}..{owned.branch}")
    return WorktreeWork(owned.branch, target, is_dirty, int(count))
