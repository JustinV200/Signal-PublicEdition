"""The `.signal-folder` file of a room folder, so a recreated or restored folder can be told from
the one the sync record describes.

Part of files/folder_mark. Device and file index alone aren't enough: ext4 gives a folder made
right after `rm -rf` the same ones. A random id in the file catches that. A restored copy brings
the id back, so the mark also has the marker file's own inode (file index) and ctime. A copy is a
new file: on Windows the file index tells it apart (the ctime read here is NTFS change time, which
a copy can keep), and on Linux a copy also can't set the ctime.
The name is excluded from sync (`.signal-*`). It is hidden so that selecting everything in the
folder and deleting it leaves the marker in place.
"""

import ctypes
import os
import re
import secrets
import stat
from pathlib import Path

from signal_rooms.files.room_paths import is_link_or_reparse

MARKER_NAME = ".signal-folder"
_ID_BYTES = 16
_ID = re.compile(rb"[0-9a-f]{32}")
_WINDOWS_HIDDEN = 0x2  # FILE_ATTRIBUTE_HIDDEN


class FolderMarkError(Exception):
    """The folder can't be marked; the message says why."""


def folder_mark(room_folder: Path) -> str:
    """The folder's mark, `id:inode:ctime`, writing a new marker when it has none or an
    unreadable one. A new marker never matches a record, so both mean a fresh start.

    Raises:
        FolderMarkError: a link or folder holds the name (never followed or replaced), or the
            marker can't be looked at, written or read back.
    """
    path = room_folder / MARKER_NAME
    try:
        found = os.lstat(path)
    except FileNotFoundError:
        found = None
    except OSError as error:
        raise FolderMarkError(f"can't look at {path}: {error}") from error
    if found is not None and (is_link_or_reparse(found) or not stat.S_ISREG(found.st_mode)):
        raise FolderMarkError(f"{path} isn't a plain file")
    mark = _read(path) if found else None
    if mark is None:
        _write(path)
        mark = _read(path)  # after the rename, which changes the ctime
    if mark is None:
        raise FolderMarkError(f"can't read {path} back")
    return mark


def _read(path: Path) -> str | None:
    """The mark, the id and the file's stat from one open handle; None when it can't be read or
    holds no id."""
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        with os.fdopen(os.open(path, flags), "rb") as handle:
            data = handle.read(2 * _ID_BYTES + 1)
            # fstat on purpose: on Windows lstat's ctime is the creation time, not change time.
            st = os.fstat(handle.fileno())
    except OSError:
        return None  # the caller writes a new marker: a fresh start
    if not _ID.fullmatch(data):
        return None
    return f"{data.decode('ascii')}:{st.st_ino}:{st.st_ctime_ns}"


def _write(path: Path) -> None:
    """Put a new id in the marker atomically.

    Raises:
        FolderMarkError: it couldn't be written.
    """
    new_id = secrets.token_hex(_ID_BYTES)
    temp = path.with_name(f"{MARKER_NAME}-{new_id[:8]}")
    try:
        try:
            with open(temp, "xb") as handle:
                handle.write(new_id.encode("ascii"))
            if os.name == "nt":
                ctypes.windll.kernel32.SetFileAttributesW(str(temp), _WINDOWS_HIDDEN)
            os.replace(temp, path)
        finally:
            temp.unlink(missing_ok=True)
    except OSError as error:
        raise FolderMarkError(f"can't write {path}: {error}") from error
