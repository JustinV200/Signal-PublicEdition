"""Copy a judged file into our state folder, reading the source exactly once.

Part of code/share. What gets sent is this copy, so the bytes judged are the bytes sent.
"""

import hashlib
import os
import stat
from pathlib import Path

from signal_rooms.code.share.model import MAX_SHARE_BYTES, ShareError, Source
from signal_rooms.files.transfer import has_space
from signal_rooms.owner_only import restrict_to_owner

DATA_NAME = "data"
_CHUNK = 1 << 20
CHANGED = "That file changed while it was being read. Share it again."


def freeze(source: Source, folder: Path) -> tuple[int, str]:
    """Copy the source to `folder`/data; returns (size, sha256).

    Raises:
        ShareError: not a plain single-link file, too big, no disk space, swapped or unreadable.
    """
    try:
        return _copy(source.real, folder / DATA_NAME)
    except OSError as error:
        raise ShareError("Couldn't copy that file.") from error


def _identity(st: os.stat_result) -> tuple[int, int]:
    return st.st_dev, st.st_ino


def _copy(real: Path, data: Path) -> tuple[int, str]:
    before = os.lstat(real)
    # A second hardlink may be a renamed `.env`.
    if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
        raise ShareError("Only a plain file with one name can be shared.")
    if before.st_size > MAX_SHARE_BYTES:
        raise ShareError(f"Files over {MAX_SHARE_BYTES >> 20} MiB aren't shared.")
    if not has_space(data.parent, before.st_size):
        raise ShareError("Not enough disk space: 5 GB always stays free.")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    with os.fdopen(os.open(real, flags), "rb") as handle:
        if _identity(os.fstat(handle.fileno())) != _identity(before):
            raise ShareError(CHANGED)
        digest = hashlib.sha256()
        create = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(data, create, 0o600), "wb") as out:
            restrict_to_owner(data)
            left = before.st_size
            while left:
                block = handle.read(min(_CHUNK, left))
                if not block:
                    raise ShareError(CHANGED)
                out.write(block)
                digest.update(block)
                left -= len(block)
    # Catches a parent swapped for a junction between the check and the open.
    after = os.lstat(real)
    moved = os.path.realpath(real) != str(real)
    if moved or _identity(after) != _identity(before) or after.st_nlink != 1:
        raise ShareError(CHANGED)
    return before.st_size, digest.hexdigest()
