"""List the room folder without following links.

Part of files/. Only regular files whose path passes `check_rel_path` are listed; excluded
folders (log/, intents/ ...) are never entered.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from signal_rooms.files.executable import has_exec_bit
from signal_rooms.files.room_paths import (
    FilePathError,
    check_rel_path,
    is_link_or_reparse,
    is_under,
    path_key,
)


@dataclass(frozen=True)
class LocalFile:
    """A regular file on disk. `ino` is 0 on Windows (DirEntry doesn't give it)."""

    path: str
    key: str
    size: int
    mtime_ns: int
    ino: int
    exec: bool


@dataclass(frozen=True)
class FolderScan:
    """What a scan found.

    Attributes:
        files: LocalFile by path key.
        unlisted: Keys of folders that couldn't be listed (nothing under them counts as gone).
        clashes: Paths skipped because an earlier name has the same key.
        folder_id: The room folder's identity (device and file index).
    """

    files: dict[str, LocalFile]
    unlisted: tuple[str, ...]
    clashes: tuple[str, ...]
    folder_id: str

    def hides(self, key: str) -> bool:
        """True when `key` is under a folder we couldn't list: it may still be there."""
        return any(is_under(key, folder) for folder in self.unlisted)


def _allowed(rel: str, is_dir: bool) -> bool:
    """True when `rel` may sync (a folder is tested with a child name, so log/ is pruned)."""
    try:
        check_rel_path(rel + "/x" if is_dir else rel)
    except FilePathError:
        return False
    return True


def _identity(st: os.stat_result) -> str:
    """What tells one folder from another at the same path."""
    return f"{st.st_dev}:{st.st_ino}"


def folder_identity(room_folder: Path) -> str:
    """The identity of the folder at this path now.

    Raises:
        OSError: it can't be looked at.
    """
    return _identity(os.lstat(room_folder))


def _same_folder(room_folder: Path, before: os.stat_result) -> bool:
    """True when the folder at this path is still the one `before` saw."""
    try:
        return _identity(os.lstat(room_folder)) == _identity(before)
    except OSError:
        return False


def scan_folder(room_folder: Path) -> FolderScan | None:
    """Scan the room folder; None when it isn't an existing plain folder (no proof of absence)."""
    try:
        root = os.lstat(room_folder)
    except OSError:
        return None
    if not os.path.isdir(room_folder) or is_link_or_reparse(root):
        return None
    files: dict[str, LocalFile] = {}
    unlisted: list[str] = []
    clashes: list[str] = []
    stack = [(str(room_folder), "")]
    while stack:
        directory, prefix = stack.pop()
        try:
            with os.scandir(directory) as listing:
                entries = sorted(listing, key=lambda entry: entry.name)
        except OSError:
            if not prefix:  # the root itself: no proof of anything
                return None
            unlisted.append(path_key(prefix[:-1]))
            continue
        for entry in entries:
            _take(entry, prefix, (stack, files, clashes), unlisted)
    if not _same_folder(room_folder, root):  # moved or swapped while we listed it
        return None
    return FolderScan(files, tuple(sorted(unlisted)), tuple(clashes), _identity(root))


def _take(entry: os.DirEntry, prefix: str, out: tuple, unlisted: list[str]) -> None:
    """Sort one directory entry into the folder stack or the file map."""
    stack, files, clashes = out
    rel = prefix + entry.name
    try:
        st = entry.stat(follow_symlinks=False)
        if entry.is_symlink() or entry.is_junction() or is_link_or_reparse(st):
            unlisted.append(path_key(rel))  # a link may hide what used to be here
            return
        is_dir = entry.is_dir(follow_symlinks=False)
        is_file = entry.is_file(follow_symlinks=False)
    except OSError:
        unlisted.append(path_key(rel))  # an entry we couldn't look at: it isn't proof of absence
        return
    if not (is_dir or is_file) or not _allowed(rel, is_dir):
        return
    if is_dir:
        stack.append((entry.path, rel + "/"))
        return
    key = path_key(rel)
    if key in files:
        clashes.append(rel)
        return
    ino = 0 if os.name == "nt" else st.st_ino
    files[key] = LocalFile(rel, key, st.st_size, st.st_mtime_ns, ino, has_exec_bit(st))
