"""Write the chosen blobs as plain read-only files.

Part of code/ask/tree. Only raw object bytes are written (never a checkout), only regular files,
never over an existing one and never with the exec bit.
"""

import os
from pathlib import Path
from typing import BinaryIO

from signal_rooms.code.ask.model import AskError
from signal_rooms.code.ask.tree.select import TreeFile
from signal_rooms.code.git import GitError, read_blobs

SCRATCH_NAME = "blobs.bin"
READ_ONLY = 0o444  # on Windows this sets the read-only flag
_WRITE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)


def _next_blob(blobs: BinaryIO, item: TreeFile) -> bytes:
    """The next object in the batch output; it must be exactly the one listed."""
    if blobs.readline() != f"{item.oid} blob {item.size}\n".encode("ascii"):
        raise AskError("git answered with another object than the one asked for")
    data = blobs.read(item.size)
    if len(data) != item.size or blobs.read(1) != b"\n":
        raise AskError("git cut an object short")
    return data


def _write_one(dest: Path, path: str, data: bytes) -> None:
    """Create the parents one by one, then the file."""
    *folders, name = path.split("/")
    current = dest
    for folder in folders:
        current = current / folder
        try:
            os.mkdir(current)
        except FileExistsError:
            if not current.is_dir():
                raise
    with os.fdopen(os.open(current / name, _WRITE_FLAGS, READ_ONLY), "wb") as out:
        out.write(data)


def write_tree(repo_path: Path, files: list[TreeFile], dest: Path) -> None:
    """Make `dest` and write `files` into it.

    The batch output is kept in a scratch file beside `dest` (never inside it) and deleted here.

    Raises:
        AskError: a blob is missing or wrong, or a file couldn't be written.
    """
    scratch = dest.parent / SCRATCH_NAME
    try:
        with scratch.open("wb") as out:
            read_blobs(repo_path, [item.oid for item in files], out)
        dest.mkdir()
        with scratch.open("rb") as blobs:
            for item in files:
                _write_one(dest, item.path, _next_blob(blobs, item))
    except (OSError, GitError) as error:
        raise AskError(f"couldn't write the tree: {error}") from error
    finally:
        scratch.unlink(missing_ok=True)
