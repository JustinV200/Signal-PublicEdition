"""The quarantine: imported skills waiting for Approve, in tools/console/.state/skills-pending/.

Layout: `<root>/<name>/skill/` holds the skill's files and `<root>/<name>/import.json`
its record (`{name, source, importedAt, reviewedDigest}`). The folder is outside
every agent's skills path, so nothing here can be loaded or run, and project deny
rules keep agent file tools out of it (.claude/settings.json). `reviewedDigest` is
the snapshot hash the last review showed (null until a review opens); Approve
installs only a snapshot that still hashes to it.

An import being replaced or removed is first renamed to `<root>/.old-<hex>/` and only then
deleted. The rename is all or nothing (a held file stops it), so an import is never left half
deleted, and outside every work folder no clean-up can take a replaced one before the new
one is in.

Names are checked against the catalog's name rule before they reach a path, so a
name can't climb out of the root. Work folders start with "." and so can never
be a skill name.

A review marks the files it read, and an import swaps files in under the same name, so
both run under one lock: a record's source and reviewed hash belong to the files beside it.
"""

import contextlib
import json
import logging
import os
import secrets
import shutil
import stat
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from signal_console.skills.catalog import NAME_PATTERN
from signal_console.skills.imports.limits import ImportRefused, taken_clash
from signal_console.skills.imports.snapshot import Snapshot, read_tree, write_tree

FILES_DIR = "skill"
RECORD_FILE = "import.json"
WORK_PREFIX = ".incoming-"
# Shorter than a work folder's path, so whatever was written through one still fits here.
OLD_PREFIX = ".old-"
log = logging.getLogger(__name__)
# One lock for every store: each request makes its own PendingStore over the same folder.
# Not re-entrant: a method holding it calls `_read`, never `read`.
_STORE_LOCK = threading.Lock()


@dataclass(frozen=True)
class PendingRecord:
    """What the quarantine knows about one import besides its files."""

    name: str
    source: str
    imported_at: float
    reviewed_digest: str | None = None

    def as_json(self) -> dict[str, Any]:
        """The record as import.json stores it (and the page sees it)."""
        return {
            "name": self.name,
            "source": self.source,
            "importedAt": self.imported_at,
            "reviewedDigest": self.reviewed_digest,
        }


class PendingStore:
    """Reads and writes the quarantine folder."""

    def __init__(self, root: Path) -> None:
        """Args: root: The skills-pending folder (made on first write)."""
        self.root = root

    def names(self) -> list[str]:
        """Every pending import's name, sorted (work folders and stray files left out)."""
        try:
            entries = list(self.root.iterdir())
        except OSError:
            return []
        return sorted(e.name for e in entries if NAME_PATTERN.fullmatch(e.name) and e.is_dir())

    def save(
        self, name: str, snapshot: Snapshot, source: str, *, replace_waiting: bool = False
    ) -> PendingRecord:
        """Put a snapshot in quarantine under `name`.

        The new copy is written beside the old and swapped in, so a failed write
        leaves the earlier import as it was. It starts unreviewed.

        Raises:
            NameClash: An import is already waiting and `replace_waiting` is false.
            ImportRefused: Files this PC can't store exactly (see write_tree), or a failed
                swap that left the earlier import aside (the words name its folder).
            OSError: The quarantine can't be written. The earlier import is as it was.
        """
        folder = self._folder(name)
        record = PendingRecord(name, source, time.time())
        with self.work_folder() as work:
            write_tree(snapshot, work / "new" / FILES_DIR, folder / FILES_DIR)
            _write_record(work / "new" / RECORD_FILE, record)
            # Only the swap is locked: writing and reading back happen before it.
            with _STORE_LOCK:
                if folder.exists() and not replace_waiting:
                    raise taken_clash(name)
                old = self._swap_in(work / "new", folder)
        if old:
            discard_tree(old)
        return record

    def _swap_in(self, new: Path, folder: Path) -> Path | None:
        """Rename `new` to `folder`, first moving an earlier import aside (lock held).

        Returns:
            Where the earlier import went, for the caller to delete, or None.
        """
        if not folder.exists():
            new.rename(folder)
            return None
        old = _set_aside(folder)
        # shortcut: a console killed between these two renames leaves the name missing, with the
        # earlier import whole in `.old-<hex>` and the new one in its work folder. Importing
        # again works; nothing restores or sweeps them.
        try:
            new.rename(folder)
        except OSError:
            _put_back(old, folder)
            raise
        return old

    def read(self, name: str) -> tuple[PendingRecord, Snapshot]:
        """The import's record and its files, hashed now.

        Raises:
            ImportRefused: Nothing is pending under the name, its record is unreadable,
                or its files break the import rules (a link appeared, say).
            OSError: A file is there but can't be read (held open, say).
        """
        with _STORE_LOCK:
            return self._read(name)

    def read_for_review(self, name: str) -> tuple[PendingRecord, Snapshot]:
        """`read`, with the files' hash recorded as reviewed, as one step.

        Raises:
            ImportRefused: As `read`.
            OSError: The record can't be written.
        """
        with _STORE_LOCK:
            record, snapshot = self._read(name)
            reviewed = replace(record, reviewed_digest=snapshot.digest)
            _write_record(self._folder(name) / RECORD_FILE, reviewed)
        return reviewed, snapshot

    def _read(self, name: str) -> tuple[PendingRecord, Snapshot]:
        """`read` without the lock."""
        folder = self._folder(name)
        try:
            raw = json.loads((folder / RECORD_FILE).read_text(encoding="utf-8"))
            record = PendingRecord(
                name, str(raw["source"]), float(raw["importedAt"]), raw.get("reviewedDigest")
            )
        # Only a missing or broken record means there is no import; a held one is intact.
        except (FileNotFoundError, NotADirectoryError, ValueError, KeyError, TypeError) as error:
            raise ImportRefused(
                f"No import named '{name}' is under Not approved any more. Import it again."
            ) from error
        return record, read_tree(folder / FILES_DIR)

    def remove(self, name: str, digest: str | None = None) -> bool:
        """Delete the import (False when there was none, or it was left).

        Args:
            name: The import.
            digest: Delete it only if its files still hash to this.

        Raises:
            ImportRefused: The import's folder is a link or junction (planted, not made
                here), so it's left alone rather than deleted through.
            OSError: It couldn't be removed (a file is held open); it is still whole.
        """
        folder = self._folder(name)
        with _STORE_LOCK:
            if folder.is_symlink() or folder.is_junction():
                raise ImportRefused(
                    f"'{name}' in the quarantine is a link, not an import. Delete it by hand."
                )
            if not folder.exists() or (digest is not None and not self._holds(name, digest)):
                return False
            aside = _set_aside(folder)
        discard_tree(aside)
        return True

    def _holds(self, name: str, digest: str) -> bool:
        """True when the import's files can be read and hash to `digest` (lock held)."""
        try:
            return self._read(name)[1].digest == digest
        except (ImportRefused, OSError):
            return False

    @contextlib.contextmanager
    def work_folder(self) -> Iterator[Path]:
        """A fresh work folder under the root, deleted (with whatever is in it) afterwards.

        A failed delete is logged, not raised: what was done in it stands either way.
        """
        work = self.root / f"{WORK_PREFIX}{secrets.token_hex(8)}"
        work.mkdir(parents=True)
        try:
            yield work
        finally:
            discard_tree(work)

    def _folder(self, name: str) -> Path:
        """The import's folder; the name is checked first so it can't leave the root."""
        if not NAME_PATTERN.fullmatch(name):
            raise ImportRefused("A skill name is 1 to 64 characters of a-z, 0-9 and -.")
        return self.root / name


def _set_aside(folder: Path) -> Path:
    """Rename an import's folder to a hidden name beside it, ready to delete.

    Raises:
        OSError: It couldn't be renamed (a file in it is held open); nothing changed.
    """
    aside = folder.parent / f"{OLD_PREFIX}{secrets.token_hex(8)}"
    folder.rename(aside)
    return aside


def _put_back(old: Path, folder: Path) -> None:
    """Restore the import that was moved aside; if that fails too, say where it is."""
    try:
        old.rename(folder)
    except OSError as error:
        log.warning("An earlier import is left in %s: %s", old.name, type(error).__name__)
        raise ImportRefused(
            "The new import couldn't be saved, and the earlier one couldn't be put back. "
            f"It is kept in the folder {old.name} in skills-pending, "
            "in Signal's tools/console/.state folder."
        ) from error


def discard_tree(path: Path) -> bool:
    """`remove_tree` for a clean-up that mustn't change the outcome.

    Returns:
        False (and a warning in the log) when something is left.
    """
    try:
        remove_tree(path)
    except OSError as error:
        log.warning("Could not delete %s: %s", path.name, type(error).__name__)
        return False
    return True


def remove_tree(path: Path) -> None:
    """Delete a folder tree, clearing read-only marks (git's object files have them on Windows).

    Raises:
        OSError: Something in it couldn't be deleted, or `path` is a link or junction
            (rmtree refuses those, and the refusal isn't swallowed).
    """

    def clear_and_retry(function: Any, failed_path: str, error: BaseException) -> None:
        # Only a read-only mark is retried. Anything else (rmtree's "is a link"
        # refusal included) is raised: chmod would follow a link to its target.
        if not isinstance(error, PermissionError):
            raise error
        os.chmod(failed_path, stat.S_IWRITE)
        function(failed_path)

    shutil.rmtree(path, onexc=clear_and_retry)


def _write_record(path: Path, record: PendingRecord) -> None:
    """Write import.json through a temp file, so a crash never leaves half a record."""
    temp = path.with_name(f"{path.name}.tmp")
    temp.write_text(json.dumps(record.as_json(), indent=2), encoding="utf-8")
    os.replace(temp, path)
