"""Half-fetched files: `<state>/rooms/<id>/transfer/<sha256>.part`, outside the shared folder.

Part of files/transfer. One part per content, whoever sent the bytes, so a file resumes from any
holder. Nothing is kept in memory: a part is its file, so it survives a restart. A crash can leave
a bad tail; `check` hashes the whole part and deletes a wrong one, so the file starts over.
"""

import hashlib
import os
import re
from collections.abc import Collection
from pathlib import Path

_PART_NAME = re.compile(r"[0-9a-f]{64}\.part")


class PartStore:
    """The parts of one room. Every method raises OSError when the disk fails."""

    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def _path(self, sha256: str) -> Path:
        return self._folder / f"{sha256}.part"

    def have(self, sha256: str, size: int) -> int:
        """Bytes held on disk; a part longer than `size` is deleted and counts as 0."""
        try:
            held = self._path(sha256).stat().st_size
        except FileNotFoundError:
            return 0
        if held > size:
            self.drop(sha256)
            return 0
        return held

    def append(self, sha256: str, offset: int, data: bytes) -> None:
        """Write `data` at `offset` of the part."""
        self._folder.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_BINARY", 0)
        with os.fdopen(os.open(self._path(sha256), flags, 0o600), "r+b") as handle:
            handle.seek(offset)
            handle.write(data)

    def check(self, sha256: str, size: int) -> Path | None:
        """The part's path when it is whole and hashes; a whole part that doesn't is deleted.
        None also for a part that isn't whole yet, which is left alone. An empty file needs no
        bytes: its part is made here."""
        if size == 0:
            self.append(sha256, 0, b"")
        if self.have(sha256, size) != size:
            return None
        with open(self._path(sha256), "rb") as handle:
            digest = hashlib.file_digest(handle, "sha256").hexdigest()
        if digest != sha256:
            self.drop(sha256)
            return None
        return self._path(sha256)

    def drop(self, sha256: str) -> None:
        """Delete the part for `sha256` (a missing one is fine)."""
        self._path(sha256).unlink(missing_ok=True)

    def keep_only(self, shas: Collection[str]) -> None:
        """Delete every part whose sha256 isn't in `shas`; other names stay."""
        if not self._folder.is_dir():
            return
        for entry in self._folder.iterdir():
            if _PART_NAME.fullmatch(entry.name) and entry.stem not in shas:
                entry.unlink(missing_ok=True)
