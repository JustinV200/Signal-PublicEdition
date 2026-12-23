"""Ask git whether two commits would merge cleanly, without writing into the clone.

Plain `git merge-tree --write-tree` writes the merged blobs and trees as loose objects into
`.git/objects`. To keep `.git` byte-identical, the new objects go to a throwaway directory
(GIT_OBJECT_DIRECTORY) while the clone's own objects are read through
GIT_ALTERNATE_OBJECT_DIRECTORIES. Security: merge-tree uses only the member's own config and
attributes, so a merge driver runs only if the member configured one locally, exactly as for
their own `git merge`.
"""

import os
import tempfile
from pathlib import Path

from signal_rooms.code.conflicts.model import ConflictError
from signal_rooms.code.git import run_git

MERGE_TIMEOUT_S = 60
# Rename detection is off on purpose, because of a rename plus a conflicting edit: with it on,
# git reports only the new name, which the peer never changed, so the pairwise filter drops the
# conflict. Off, it shows as a modify/delete of the old name on both sides. Known trade-offs: a
# plain rename vs an edit of the old file warns although git would merge it cleanly, and a
# rename to two different names is not reported.
MERGE_TREE_ARGS = [
    "-c",
    "merge.renames=false",
    "merge-tree",
    "--write-tree",
    "--no-messages",
    "--name-only",
    "-z",
]
CONFLICT_EXIT = 1  # merge-tree: 0 clean, 1 conflicts, anything else is an error


def objects_dir(root: Path) -> str:
    """The clone's absolute objects directory (right for linked worktrees too).

    Raises:
        ConflictError: The path has a character git would split or unquote in the alternates
            variable.
        GitError: git couldn't answer.
    """
    path = run_git(root, ["rev-parse", "--path-format=absolute", "--git-path", "objects"])
    if os.pathsep in path or path.startswith('"'):
        raise ConflictError("the repo's .git folder has a path git can't use for a conflict check")
    return path


def conflicted_paths(root: Path, ours: str, theirs: str, objects: str) -> frozenset[str]:
    """Paths where merging commit `theirs` into `ours` conflicts (empty when it merges cleanly).

    Raises:
        GitError: merge-tree failed (for example unrelated histories or a missing object).
    """
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as scratch:
        env = {"GIT_OBJECT_DIRECTORY": scratch, "GIT_ALTERNATE_OBJECT_DIRECTORIES": objects}
        out = run_git(
            root,
            [*MERGE_TREE_ARGS, ours, theirs],
            timeout_s=MERGE_TIMEOUT_S,
            env=env,
            ok_codes=(0, CONFLICT_EXIT),
        )
    _tree, *paths = out.split("\0")
    return frozenset(path for path in paths if path)
