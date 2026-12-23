"""Stage one repo: its bundle, its record and the files to take as they are."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.parts import Part
from signal_backup.staging.git import Bundle, require_own_repo, stage_bundle
from signal_backup.staging.worktrees import (
    Sorting,
    list_worktrees,
    unnamable,
    worktree_roots,
    write_record,
)


@dataclass
class StagedRepo:
    """The files to back up as they are, by checkout, and what went wrong."""

    roots: dict[Path, list[Path]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)


def stage_repo(part: Part, git_dir: Path, sorting: Sorting) -> StagedRepo:
    """Write <name>.bundle and <name>.json into `git_dir`. A failure is a problem, not an error:
    the rest is still backed up.
    """
    name = part.id.removeprefix("git:")
    staged = StagedRepo()
    try:
        str(part.path).encode("utf-8")
    except UnicodeEncodeError:
        # restic is handed the paths as UTF-8, so nothing of this repo can be listed for it.
        shown = os.fsencode(part.path).decode("utf-8", "replace")
        staged.problems.append(f"not backed up, the folder's name isn't UTF-8: {shown}")
        return staged
    try:
        require_own_repo(part.path)
        worktrees = list_worktrees(part.path)
    except (BackupError, OSError) as error:
        staged.problems.append(f"{part.id}: {error}")
        return staged
    staged.problems += unnamable(worktrees, sorting.is_covered)
    bundle = Bundle("", {})
    try:
        bundle = stage_bundle(part.path, git_dir / f"{name}.bundle", [w.head for w in worktrees])
    except BackupError as error:
        staged.problems.append(f"{part.id}: {error}")
    try:
        staged.roots, problems = worktree_roots(worktrees, sorting)
        staged.problems += problems
        write_record(git_dir / f"{name}.json", part.path, bundle, worktrees)
    except (BackupError, OSError) as error:
        staged.problems.append(f"{part.id}: {error}")
    return staged
