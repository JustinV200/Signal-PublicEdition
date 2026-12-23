"""Where manager worktrees live and how a stored worktree path is proven to be one of ours.

Layout (plan D4): `<repo parent>/.signal-worktrees/<repo>/<slug>` on branch
`mgr/<slug>`, outside the checkout so it never shows in `git status`.

A worktree path read back from agents.json is data on disk and may be
hand-edited, so before land or remove touches it, find_owned_worktree checks
that it resolves inside the repo roots, sits in that layout, and that git
lists it as a worktree of the derived repo on an `mgr/` or `scratch/` branch.
"""

import os
import re
import secrets
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from claude_sessions.repos.containment import RepoNotFoundError, is_within, require_inside_roots
from claude_sessions.repos.worktrees.git import WorktreeError, run_git

WORKTREES_DIR_NAME = ".signal-worktrees"
BRANCH_PREFIX = "mgr/"
# A scratch manager (plan D11) never lands; its worktree is thrown away.
SCRATCH_PREFIX = "scratch/"
DEFAULT_SLUG_BASE = "manager"
MAX_SLUG_BASE_CHARS = 40
# Random hex bytes after the name, so two managers with one name never share a worktree.
SLUG_SUFFIX_BYTES = 3
_NOT_SLUG_CHARS = re.compile(r"[^a-z0-9]+")
_PORCELAIN_WORKTREE = "worktree "
_PORCELAIN_BRANCH = "branch refs/heads/"


@dataclass(frozen=True)
class OwnedWorktree:
    """A manager worktree that passed every ownership check.

    Attributes:
        path: The worktree folder, fully resolved.
        repo: The main checkout it belongs to, fully resolved.
        branch: Its `mgr/...` or `scratch/...` branch, as git reports it.
    """

    path: Path
    repo: Path
    branch: str

    @property
    def is_scratch(self) -> bool:
        """Whether this is a scratch worktree (never landed, deleted even unmerged)."""
        return self.branch.startswith(SCRATCH_PREFIX)


def worktrees_folder(repo: Path) -> Path:
    """The folder that holds a repo's manager worktrees (not created here)."""
    return repo.parent / WORKTREES_DIR_NAME / repo.name


def new_slug(name: str | None) -> str:
    """A folder- and branch-safe name for a new manager: its name, cut short, plus random hex.

    Args:
        name: The manager's label, or None.

    Returns:
        e.g. "fix-login-3fa9c1".
    """
    base = _NOT_SLUG_CHARS.sub("-", (name or "").lower()).strip("-")[:MAX_SLUG_BASE_CHARS]
    return f"{base.strip('-') or DEFAULT_SLUG_BASE}-{secrets.token_hex(SLUG_SUFFIX_BYTES)}"


def default_branch(repo: Path) -> str:
    """The branch managers land on: origin's HEAD branch, else the main checkout's branch.

    Raises:
        WorktreeError: Neither is known (no origin HEAD and a detached main checkout).
    """
    try:
        return run_git(repo, "symbolic-ref", "--short", "refs/remotes/origin/HEAD").split("/", 1)[1]
    except WorktreeError:
        return run_git(repo, "symbolic-ref", "--short", "HEAD")


def find_owned_worktree(worktree_text: str, roots: Iterable[Path]) -> OwnedWorktree:
    """Prove a stored worktree path is a manager worktree this tool created, re-checked now.

    Args:
        worktree_text: The path from an agent record.
        roots: The configured repo roots.

    Returns:
        The worktree, its repo and its branch.

    Raises:
        WorktreeError: Missing, outside the roots, not in the layout, equal to or
            holding a repo root, or not a git worktree of its repo on an `mgr/` branch.
    """
    roots = tuple(roots)
    try:
        path = require_inside_roots(worktree_text, roots)
        if path.parent.parent.name != WORKTREES_DIR_NAME:
            raise WorktreeError(f"{path} isn't in a {WORKTREES_DIR_NAME} folder.")
        repo = require_inside_roots(path.parents[2] / path.parent.name, roots)
    except RepoNotFoundError as error:
        raise WorktreeError(str(error)) from error
    # The layout already rules this out unless a root sits inside the worktrees folder.
    if any(is_within(Path(root).resolve(), path) for root in roots) or is_within(repo, path):
        raise WorktreeError(f"{path} is or holds a repo root; it is never deleted.")
    branch = _listed_branch(repo, path)
    if branch is None or not branch.startswith((BRANCH_PREFIX, SCRATCH_PREFIX)):
        raise WorktreeError(
            f"{path} isn't a {BRANCH_PREFIX} or {SCRATCH_PREFIX} worktree of {repo}."
        )
    return OwnedWorktree(path, repo, branch)


def _listed_branch(repo: Path, path: Path) -> str | None:
    """The branch git lists for path among repo's linked worktrees, or None if not listed."""
    blocks = run_git(repo, "worktree", "list", "--porcelain").split("\n\n")
    # The first block is the main checkout itself, never a manager worktree.
    for block in blocks[1:]:
        lines = block.splitlines()
        listed = lines[0].removeprefix(_PORCELAIN_WORKTREE) if lines else ""
        if _same_folder(Path(listed), path):
            branches = [line for line in lines if line.startswith(_PORCELAIN_BRANCH)]
            return branches[0].removeprefix(_PORCELAIN_BRANCH) if branches else None
    return None


def _same_folder(listed: Path, path: Path) -> bool:
    """Whether git's listed path (forward slashes on Windows) is the same folder as path."""
    return os.path.normcase(str(listed.resolve())) == os.path.normcase(str(path))


# A private job's worktree folder is this and 8 hex digits, and its branch mgr/ plus that
# (daemon.private). The backup and the cloud agents' deny rules go by the name.
PRIVATE_SLUG_PREFIX = "private-s-"
_PRIVATE_SLUG = re.compile(PRIVATE_SLUG_PREFIX + "[0-9a-f]{8}")


def is_private_folder(folder: str | Path) -> bool:
    """Whether a folder is in a private job's worktree, kept ones included."""
    return any(_PRIVATE_SLUG.fullmatch(part) for part in Path(folder).parts)
