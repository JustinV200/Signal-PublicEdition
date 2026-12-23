"""Worktree copies inside a backed-up folder: their unchanged files are on a branch, so only what
git calls changed or untracked, and their `.scratch`, need saving.

A copy git can't fully speak for is kept whole.
"""

import os
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.parts import Excludes, Part, escaped, is_literal
from signal_backup.staging.git import require_own_repo, run_git, try_git
from signal_backup.staging.trees import real_path
from signal_backup.staging.worktrees import changed_paths, list_worktrees


def copy_patterns(parts: list[Part], trees: list[Part]) -> list[tuple[str, str]]:
    """(line, reason) for each linked worktree strictly inside a tree part: drop what's in it,
    keep its `.scratch`. The changed files are asked for one by one, by `worktree_roots`.

    Args:
        parts: All parts; the git ones name the repos.
        trees: The tree and file parts, each at the place it really is.

    Raises:
        BackupError: git couldn't be run.
    """
    worktrees: list[tuple[Path, Path, set[str]]] = []  # repo, real path, the repo's checkouts
    checkouts: list[Path] = []
    for part in parts:
        if part.kind != "git" or not part.exists:
            continue
        try:
            require_own_repo(part.path)
            found = list_worktrees(part.path)
        except (BackupError, OSError):
            continue  # its copies are kept whole; stage_repo names the failure
        everyone = {os.path.normcase(w.path) for w in found}
        checkouts += [real_path(w.path) for w in found]
        worktrees += [(w.path, real_path(w.path), everyone) for w in found[1:]]
    lines: list[tuple[str, str]] = []
    roots = [tree.path for tree in trees if tree.kind == "tree"]
    for path, real, everyone in worktrees:
        if not any(real != root and real.is_relative_to(root) for root in roots):
            continue
        holds_another = any(other != real and other.is_relative_to(real) for other in checkouts)
        line = escaped(real)
        if holds_another or line is None or not is_literal(real):
            continue
        if _is_readable(path, everyone):
            scratch = os.path.join(line, ".scratch")
            lines += [(os.path.join(line, "*"), "worktrees"), (f"!{scratch}", "worktrees")]
    return lines


def _is_readable(worktree: Path, everyone: set[str]) -> bool:
    try:
        require_own_repo(worktree)
        changed_paths(worktree, everyone, Excludes().is_rebuilt)
        return is_fully_listed(worktree)
    except (BackupError, OSError):
        return False


def is_fully_listed(worktree: Path) -> bool:
    """Whether git's lists of changed and untracked files can be trusted to be all of them: it
    complains about nothing, every name it gives leads to a file, no file is marked to be
    looked past, and there's no submodule (a new file in one is on neither list).

    Raises:
        BackupError: git failed.
    """
    others = try_git(worktree, "ls-files", "-o", "--exclude-standard", "-z")
    if others.code != 0 or others.err.strip():
        return False  # a folder it couldn't open is only a warning to git
    names = others.out.split("\0")
    if try_git(worktree, "rev-parse", "-q", "--verify", "HEAD").code == 0:
        quiet = ("-c", "diff.autoRefreshIndex=false")
        diff = ("diff", "--name-only", "--diff-filter=d", "-z", "HEAD")
        names += run_git(worktree, *quiet, *diff).split("\0")
    if any("\ufffd" in n or not os.path.lexists(worktree / n.rstrip("/")) for n in names if n):
        return False
    if any(e.startswith("160000 ") for e in run_git(worktree, "ls-files", "-s", "-z").split("\0")):
        return False
    # `S` is skip-worktree, a lowercase letter assume-unchanged: diff passes over both.
    tags = (entry[:1] for entry in run_git(worktree, "ls-files", "-v", "-z").split("\0") if entry)
    return not any(tag == "S" or tag.islower() for tag in tags)
