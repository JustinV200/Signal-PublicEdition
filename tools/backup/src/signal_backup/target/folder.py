"""A target that is a plain folder, usually on another drive."""

# The class has a method named `list`, which would shadow the builtin in annotations.
from __future__ import annotations

import os
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from signal_backup.engine import KINDS, RepoFile
from signal_backup.errors import TargetError
from signal_backup.target.base import (
    PC_NAME_FILE,
    TOP_FOLDER,
    RemoteFile,
    is_repo_name,
    text_files,
)

_GONE = "the backup folder isn't there (is the drive plugged in?)"


@contextmanager
def _in_words(doing: str) -> Iterator[None]:
    """Turn an OSError into a TargetError that says what failed."""
    try:
        yield
    except OSError as error:
        raise TargetError(f"the backup folder: {doing} failed: {error}") from error


def _write_file(path: Path, source) -> None:
    """Write `source` (an open binary file) to `path` so it's whole or not there at all."""
    part = path.with_name(path.name + ".part")
    try:
        with part.open("wb") as out:
            shutil.copyfileobj(source, out)
            out.flush()
            os.fsync(out.fileno())
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


class FolderTarget:
    """See `Target`. Only `prepare` creates folders, so an unplugged drive is never written."""

    overwrites = True

    def __init__(self, root: Path, pc_id: str) -> None:
        self.label = f"folder {root}"
        self._root = root
        self._pc = root / TOP_FOLDER / pc_id

    def _folder(self, kind: str) -> Path:
        folder = self._pc if kind == "config" else self._pc / kind
        if not folder.is_dir():
            raise TargetError(_GONE)
        return folder

    def prepare(self, host: str) -> None:
        """Make this PC's folders and text files. The chosen folder itself must already exist."""
        if not self._root.is_dir():
            raise TargetError(_GONE)
        with _in_words("setting it up"):
            for kind in KINDS[1:]:
                (self._pc / kind).mkdir(parents=True, exist_ok=True)
            for name, text in text_files(host).items():
                (self._pc / name).write_text(text, encoding="utf-8")

    def list(self, kind: str) -> dict[str, RemoteFile]:
        """See `Target.list`. Half-written `*.part` files aren't repo names, so they don't show."""
        folder = self._folder(kind)
        with _in_words("listing it"), os.scandir(folder) as entries:
            return {
                entry.name: RemoteFile(entry.name, entry.stat().st_size)
                for entry in entries
                if is_repo_name(kind, entry.name) and entry.is_file()
            }

    def upload(self, files: list[RepoFile]) -> None:
        """See `Target.upload`."""
        for file in files:
            folder = self._folder(file.kind)
            with _in_words("copying to it"), file.path.open("rb") as source:
                _write_file(folder / file.name, source)

    def download(self, kind: str, names: list[str], into: Path) -> None:
        """See `Target.download`."""
        folder = self._folder(kind)
        with _in_words("reading from it"):
            into.mkdir(parents=True, exist_ok=True)
            for name in names:
                shutil.copyfile(folder / name, into / name)

    def remove(self, kind: str, names: list[str]) -> None:
        """See `Target.remove`."""
        folder = self._folder(kind)
        with _in_words("deleting from it"):
            for name in names:
                (folder / name).unlink(missing_ok=True)

    def clear_trash(self) -> int:
        """See `Target.clear_trash`. `remove` deletes at once, so there's no trash."""
        return 0

    def pcs(self) -> dict[str, str]:
        """See `Target.pcs`."""
        if not self._root.is_dir():
            raise TargetError(_GONE)
        top = self._root / TOP_FOLDER
        found = {}
        with _in_words("listing it"):
            for folder in sorted(top.iterdir()) if top.is_dir() else []:
                if folder.is_dir():
                    named = folder / PC_NAME_FILE
                    text = (
                        named.read_text(encoding="utf-8", errors="replace")
                        if named.is_file()
                        else ""
                    )
                    found[folder.name] = text.strip()
        return found
