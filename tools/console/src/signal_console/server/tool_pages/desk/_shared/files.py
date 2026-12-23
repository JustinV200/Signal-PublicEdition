"""Small file facts the desk providers share: a folder's newest files, line counts, times.

Reads only metadata and (for `count_lines`) newline bytes; no file's text is returned.
"""

import os
from datetime import datetime
from pathlib import Path
from typing import Any

CHUNK_BYTES = 1024 * 1024
KIB = 1024
MIB = KIB * KIB


def size_words(size: int) -> str:
    """A byte count as the page words it: `412 B`, `3.2 KB`, `1.2 MB` (as web `formatSize`)."""
    if size < KIB:
        return f"{size} B"
    unit, name = (KIB, "KB") if size < MIB else (MIB, "MB")
    return f"{size / unit:.1f}".removesuffix(".0") + f" {name}"


def iso_mtime(path: Path) -> str | None:
    """The local ISO modified time of `path`, or None when it can't be read."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat()
    except OSError:
        return None


def repo_path(repo_root: Path, path: Path) -> str:
    """`path` relative to the repo with forward slashes, else as it is."""
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return str(path)


def list_files(folder: Path, suffix: str | None, limit: int) -> tuple[list[dict[str, Any]], int]:
    """The newest regular files directly in `folder` (no recursion, no symlink follow).

    Args:
        folder: The folder; a missing one lists nothing.
        suffix: Keep only names ending with it (case-insensitive), or None for all.
        limit: How many to return.

    Returns:
        (`[{name, bytes, modified}]` newest first, the count of all matches).
    """
    found: list[tuple[float, str, int]] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if suffix and not entry.name.lower().endswith(suffix.lower()):
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                info = entry.stat(follow_symlinks=False)
                found.append((info.st_mtime, entry.name, info.st_size))
    except OSError:
        return [], 0
    found.sort(reverse=True)
    rows = [
        {
            "name": name,
            "bytes": size,
            "modified": datetime.fromtimestamp(mtime).astimezone().isoformat(),
        }
        for mtime, name, size in found[:limit]
    ]
    return rows, len(found)


def count_lines(path: Path, max_bytes: int) -> int | None:
    """The newline count of `path`, or None when it is over `max_bytes` or unreadable."""
    try:
        if path.stat().st_size > max_bytes:
            return None
        count = 0
        with path.open("rb") as handle:
            while chunk := handle.read(CHUNK_BYTES):
                count += chunk.count(b"\n")
        return count
    except OSError:
        return None
