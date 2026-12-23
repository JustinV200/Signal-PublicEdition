"""remove_worktree: deletes a removed manager's worktree and branch.

Deleted when clean and merged, or at once for a scratch manager.

The path comes from agents.json, which can be hand-edited, so ownership is
re-checked right before deleting (layout.find_owned_worktree). Deleting is
left to git: `git worktree remove` without --force refuses a dirty worktree,
and the branch goes only after `merge-base --is-ancestor` proved it merged,
so nothing here deletes files itself. `git worktree remove` still deletes
the worktree's ignored files (e.g. `.env`, build output) with it. The one
exception is a scratch manager's worktree (plan D11): force-removed, dirty or
unmerged, but only when the caller says the agent's record is scratch AND the
branch is `scratch/`; the branch name alone is never trusted, since an agent
can rename its branch.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.worktrees.git import git_succeeds, run_git
from claude_sessions.repos.worktrees.layout import default_branch, find_owned_worktree


@dataclass(frozen=True)
class RemoveResult:
    """What happened to a worktree.

    Attributes:
        path: The worktree path as stored.
        is_removed: Whether the worktree and its branch were deleted.
        reason: Why it was kept, or None when removed.
    """

    path: str
    is_removed: bool
    reason: str | None = None


def remove_worktree(
    worktree_text: str, roots: Iterable[Path], *, scratch: bool = False
) -> RemoveResult:
    """Delete a manager worktree and its branch when it is clean and merged; keep it otherwise.

    A scratch worktree (record says scratch and the branch is `scratch/`) is deleted
    regardless of changes or merge state.

    Args:
        worktree_text: The worktree path from the agent's record.
        roots: The configured repo roots.
        scratch: Whether the agent's record says it is a scratch manager.

    Returns:
        Removed, or kept with the reason (dirty or unmerged).

    Raises:
        WorktreeError: The path isn't a manager worktree this tool created, or git fails.
    """
    owned = find_owned_worktree(worktree_text, roots)
    if scratch and owned.is_scratch:
        # Scratch work is disposable: dirty or unmerged, it goes (plan D11).
        run_git(owned.repo, "worktree", "remove", "--force", str(owned.path))
        run_git(owned.repo, "branch", "-D", owned.branch)
        return RemoveResult(worktree_text, True)
    if run_git(owned.path, "status", "--porcelain"):
        return RemoveResult(worktree_text, False, "it has uncommitted changes")
    target = default_branch(owned.repo)
    if not git_succeeds(owned.repo, "merge-base", "--is-ancestor", owned.branch, target):
        return RemoveResult(worktree_text, False, f"{owned.branch} isn't merged into {target}")
    run_git(owned.repo, "worktree", "remove", str(owned.path))
    # -D, not -d: -d checks against the main checkout's HEAD, which may be another
    # branch; the --is-ancestor check above already proved it merged into target.
    run_git(owned.repo, "branch", "-D", owned.branch)
    return RemoveResult(worktree_text, True)
