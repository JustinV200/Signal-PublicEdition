"""Find the git repos under the repo roots, whose unpushed work gets backed up."""

import os
from collections.abc import Iterable
from pathlib import Path

# A repo may sit this many folders below a repo root.
MAX_DEPTH = 3


def find_repos(roots: Iterable[Path], own: Path) -> list[Path]:
    """Every repo at most MAX_DEPTH folders below a root, dot folders and node_modules skipped,
    and `own` (Signal's checkout) wherever it is.

    A linked worktree isn't one: it's reached through its repo.
    """
    found: dict[str, Path] = {}
    for root in roots:
        _scan(root, 0, found)
    if _is_repo(own) and not any(os.path.samefile(own, repo) for repo in found.values()):
        found[os.path.normcase(own)] = own
    return [found[key] for key in sorted(found)]


def _scan(folder: Path, depth: int, found: dict[str, Path]) -> None:
    if _is_repo(folder):
        found[os.path.normcase(folder)] = folder
    if depth == MAX_DEPTH:
        return
    try:
        with os.scandir(folder) as entries:
            below = [
                Path(entry.path)
                for entry in entries
                if entry.is_dir(follow_symlinks=False)
                and not entry.is_junction()
                and not entry.name.startswith(".")
                and entry.name != "node_modules"
            ]
    except OSError:
        return  # a folder we may not list (Windows has several); no repo of ours is in one
    for child in below:
        _scan(child, depth + 1, found)


def _is_repo(folder: Path) -> bool:
    """A `.git` folder, or a `.git` file that isn't a linked worktree's (a submodule)."""
    dot_git = folder / ".git"
    try:
        if not dot_git.is_file():
            return dot_git.is_dir()
        target = dot_git.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return False
    return Path(target.removeprefix("gitdir:").strip()).parent.name != "worktrees"
