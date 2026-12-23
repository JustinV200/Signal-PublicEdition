"""The files of a restic repo, as the mirror sees them.

Every file except `config` is named by the SHA-256 of its contents, so damage shows without
the key.
"""

import hashlib
import os
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

# Upload order: a snapshot lands only after everything it points at.
KINDS = ("config", "keys", "data", "index", "snapshots")
# Anything else in those folders (restic's temp files) isn't a repo file.
_NAME = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class RepoFile:
    """One file of the repo. `config`'s name is "config"."""

    kind: str
    name: str
    size: int
    path: Path


def repo_path(repo: Path, kind: str, name: str) -> Path:
    """Where restic keeps the file: data files sit in a subfolder of their first two characters."""
    if kind == "config":
        return repo / "config"
    if kind == "data":
        return repo / "data" / name[:2] / name
    return repo / kind / name


def scan_repo(repo: Path) -> dict[tuple[str, str], RepoFile]:
    """Every repo file, keyed by (kind, name). Locks and temp files are left out.

    Raises:
        OSError: The repo couldn't be read.
    """
    found: dict[tuple[str, str], RepoFile] = {}
    config = repo / "config"
    if config.is_file():
        found["config", "config"] = RepoFile("config", "config", config.stat().st_size, config)
    for kind in KINDS[1:]:
        for entry in _entries(repo / kind, depth=2 if kind == "data" else 1):
            if _NAME.fullmatch(entry.name) and entry.is_file():
                path = Path(entry.path)
                found[kind, entry.name] = RepoFile(kind, entry.name, entry.stat().st_size, path)
    return found


def _entries(folder: Path, depth: int) -> Iterator[os.DirEntry]:
    """What lies `depth` folders down. A folder that isn't there holds nothing; one that can't be
    read is an OSError (glob would skip it without a word).
    """
    try:
        with os.scandir(folder) as entries:
            found = list(entries)
    except FileNotFoundError:
        return
    for entry in found:
        if depth == 1:
            yield entry
        elif entry.is_dir():
            yield from _entries(Path(entry.path), depth - 1)


def file_sha256(path: Path) -> str:
    """The file's SHA-256 as hex.

    Raises:
        OSError: It couldn't be read.
    """
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def is_intact(file: RepoFile) -> bool:
    """Whether the contents still match the name. `config` isn't named that way: True.

    Raises:
        OSError: It couldn't be read.
    """
    return file.kind == "config" or file_sha256(file.path) == file.name
