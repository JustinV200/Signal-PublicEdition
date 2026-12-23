"""Read a local skill folder into memory for import, refusing anything but plain files.

Part of skills/. A port of the console's `skills/imports/snapshot.py` `read_tree` (tools stay
standalone). Links, junctions, other reparse points, hardlinks and special files are refused;
each file is checked to be the same one after opening.
"""

import os
import stat
from pathlib import Path

from signal_rooms.files import is_link_or_reparse
from signal_rooms.skills.model import (
    MAX_FILES,
    MAX_TOTAL_BYTES,
    SkillFile,
    SkillRefused,
    SkillSnapshot,
)

_OPEN_FLAGS = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)


def _refused(words: str) -> SkillRefused:
    return SkillRefused("import", words)


def _check_entry(info: os.stat_result, relative: str) -> None:
    """Refuse a link, a hardlink or a special file."""
    if is_link_or_reparse(info):
        raise _refused(f"Links aren't allowed in a skill: {relative} is a link.")
    if stat.S_ISDIR(info.st_mode):
        return
    if not stat.S_ISREG(info.st_mode):
        raise _refused(f"Only plain files are allowed in a skill: {relative} isn't one.")
    if info.st_nlink > 1:
        raise _refused(f"Hardlinks aren't allowed in a skill: {relative} is one.")


def _read_file(path: Path, checked: os.stat_result, relative: str) -> bytes:
    """The bytes, refused if what was opened isn't the file that was checked."""
    with os.fdopen(os.open(path, _OPEN_FLAGS), "rb") as handle:
        opened = os.fstat(handle.fileno())
        swapped = (opened.st_dev, opened.st_ino) != (checked.st_dev, checked.st_ino)
        data = b"" if swapped else handle.read(checked.st_size + 1)
    plain = stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1
    if swapped or not plain or len(data) != checked.st_size:
        raise _refused(f"{relative} changed while it was being read. Import it again.")
    return data


def _walk(root: Path) -> list[SkillFile]:
    """Every file under `root`; folders count toward the cap, so empty ones can't walk on."""
    files: list[SkillFile] = []
    total = count = 0
    folders = [(root, "")]
    while folders:
        folder, prefix = folders.pop()
        for name in sorted(os.listdir(folder)):
            path, relative = folder / name, prefix + name
            # os.lstat, not a DirEntry's stat: on Windows that has no inode or link count.
            info = os.lstat(path)
            _check_entry(info, relative)
            is_folder = stat.S_ISDIR(info.st_mode)
            count, total = count + 1, total + (0 if is_folder else info.st_size)
            if count > MAX_FILES or total > MAX_TOTAL_BYTES:
                limit = f"{MAX_FILES} files and folders and {MAX_TOTAL_BYTES >> 20} MB"
                raise SkillRefused("too_big", f"A skill can hold at most {limit}.")
            if is_folder:
                folders.append((path, relative + "/"))
            else:
                files.append(SkillFile(relative, _read_file(path, info, relative)))
    return files


def read_folder(folder: str) -> SkillSnapshot:
    """The skill in the local `folder` (an absolute path, not a network one).

    Raises:
        SkillRefused: a bad path, a link or special file, over the caps, or unreadable.
    """
    root = Path(folder)
    # Two leading slashes of either kind is a network or device path on Windows.
    if folder[:2].replace("\\", "/") == "//" or not root.is_absolute():
        raise _refused("The skill folder must be a full local path.")
    try:
        info = os.lstat(root)
        if is_link_or_reparse(info) or not stat.S_ISDIR(info.st_mode):
            raise _refused("The skill must be a plain folder, not a link or a file.")
        files = _walk(root)
    except OSError as error:
        raise _refused(f"Can't read the skill folder ({error.strerror}).") from error
    return SkillSnapshot(tuple(sorted(files, key=lambda f: f.path)))
