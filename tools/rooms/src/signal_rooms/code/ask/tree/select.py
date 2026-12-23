"""Which files of the member's filtered tree go into the agent's folder.

Part of code/ask/tree. Stricter than the WIP tree: that one keeps the base version of an excluded
path, here every path `is_shared` refuses is left out whatever its version.
"""

from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.code.ask.model import NO_REPO, TOO_LARGE, Refused
from signal_rooms.code.git import OBJECT_ENV, run_git
from signal_rooms.code.repos import LinkedRepo, is_shared
from signal_rooms.code.snapshot import FilteredTree
from signal_rooms.files import FilePathError, check_rel_path, path_key

# Plain files only: this drops symlinks (120000) and gitlinks (160000).
FILE_MODES = ("100644", "100755")
MAX_FILE_BYTES = 5 * 1024 * 1024
MAX_FILES = 20_000
MAX_TOTAL_BYTES = 200 * 1024 * 1024
LIST_TIMEOUT_S = 60


@dataclass(frozen=True)
class TreeFile:
    """One file to write: its repo path, blob id and size."""

    path: str
    oid: str
    size: int


def _entry(line: str) -> TreeFile | None:
    """A `ls-tree -l` line as a plain file, or None for anything else."""
    meta, _, path = line.partition("\t")
    mode, _, oid, size = meta.split()
    # U+FFFD: run_git replaced bytes that weren't UTF-8, so this isn't the file's real name.
    if mode not in FILE_MODES or "\ufffd" in path:
        return None
    return TreeFile(path, oid, int(size))


def _may_copy(repo: LinkedRepo, branch: str, item: TreeFile) -> bool:
    """Shared by the member's rules, safe as a file name everywhere, and not too big.

    check_rel_path also refuses the names that steer git or the agent (CLAUDE.md, .claude,
    .mcp.json), at any depth and in any case. The `repo/` prefix keeps it from refusing a
    repo's own top-level names that only mean something in a room folder (log/, room.json).
    """
    if not is_shared(repo, branch, item.path) or item.size > MAX_FILE_BYTES:
        return False
    try:
        check_rel_path(f"repo/{item.path}")
    except FilePathError:
        return False
    return True


def select_files(repo: LinkedRepo, tree: FilteredTree) -> tuple[list[TreeFile], bool]:
    """The tree's files that may go into the folder, and whether any were left out.

    Raises:
        Refused: nothing is left, or there is too much to share.
        GitError: the tree couldn't be listed.
    """
    args = ["ls-tree", "-r", "-l", "-z", "--full-tree", tree.tree]
    listing = run_git(Path(repo.path), args, timeout_s=LIST_TIMEOUT_S, env=OBJECT_ENV)
    entries = [_entry(line) for line in listing.split("\0") if line]
    kept = [
        item
        for item in entries
        if item and path_key(item.path) not in tree.hidden and _may_copy(repo, tree.branch, item)
    ]
    # Names equal ignoring case would overwrite each other on Windows: keep neither.
    seen = Counter(path_key(item.path) for item in kept)
    # So would a file named like a folder ("docs" beside "Docs/"): the file goes.
    folders = {key[:end] for key in seen for end, char in enumerate(key) if char == "/"}
    files = [
        item
        for item in kept
        if seen[path_key(item.path)] == 1 and path_key(item.path) not in folders
    ]
    if len(files) > MAX_FILES or sum(item.size for item in files) > MAX_TOTAL_BYTES:
        raise Refused(TOO_LARGE)
    if not files:
        raise Refused(NO_REPO)
    return files, tree.held_back or len(files) < len(entries)
