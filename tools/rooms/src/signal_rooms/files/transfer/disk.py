"""Filesystem helpers for placing a file in a room folder, all link-safe.

Part of files/transfer. Parent folders are made one `os.mkdir` at a time, a file is copied into a
`.signal-part-*` temp in its own folder (exclusive create, hashed as it goes, fsynced), and only
`place.py` then `os.replace`s it. Nothing here creates links or sets exec bits.
"""

import hashlib
import logging
import os
import re
import secrets
import shutil
import stat
import sys
import time
import unicodedata
from pathlib import Path
from typing import BinaryIO

from signal_rooms.files import SyncRecord, safe_room_path
from signal_rooms.files.reading import HASH_CHUNK
from signal_rooms.files.room_paths import is_link_or_reparse

log = logging.getLogger(__name__)
TEMP_PREFIX = ".signal-part-"
TEMP_MAX_AGE_S = 24 * 3600.0  # an older temp is a crash's leftover, not a copy in progress
_TEMP_NAME = re.compile(re.escape(TEMP_PREFIX) + r"[0-9a-f]{16}")  # as `copy_verified` names them
DISK_RESERVE_BYTES = 5 << 30  # free space we always leave
# Zone 3 is "the Internet": Office and SmartScreen then treat the file with care.
_ZONE_DATA = "[ZoneTransfer]\r\nZoneId=3\r\n"


class PlaceRefused(Exception):
    """A file can't be placed (or removed or renamed) right now; str() says why."""


def _fold(name: str) -> str:
    return unicodedata.normalize("NFC", name).casefold()


def disk_rel(folder: Path, rel: str) -> str:
    """`rel` spelled as it is on disk (a folder `Docs` for `docs`), segment by segment.

    A segment that isn't there yet, and everything after it, keeps its given spelling. The
    sync record uses this spelling so two members never bounce a case-only rename.
    """
    found: list[str] = []
    current = folder
    segments = rel.split("/")
    for index, segment in enumerate(segments):
        try:
            with os.scandir(current) as entries:
                names = [entry.name for entry in entries]
        except OSError:
            return "/".join(found + segments[index:])
        match = (
            segment
            if segment in names
            else next((name for name in sorted(names) if _fold(name) == _fold(segment)), segment)
        )
        found.append(match)
        current = current / match
    return "/".join(found)


def matches_record(path: Path, record: SyncRecord | None) -> bool:
    """True when nothing of ours is in the way at `path`.

    With no record the path must be absent. With a record it must be a regular file (no link or
    reparse point) whose size and mtime are what we last synced, so it holds no local edit.
    """
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return record is None
    except OSError:
        return False
    if record is None:
        return False
    return (
        not is_link_or_reparse(st)
        and stat.S_ISREG(st.st_mode)
        and (st.st_size, st.st_mtime_ns) == (record.size, record.mtime_ns)
    )


def make_parents(folder: Path, rel: str) -> Path:
    """Create the missing parent folders of `rel` and return its absolute path.

    Raises:
        FilePathError: a bad path, or a link or file on the way (checked before and after).
    """
    safe_room_path(folder, rel)  # refuse a bad path or a link before creating anything
    current = folder
    for segment in rel.split("/")[:-1]:
        current = current / segment
        if not os.path.lexists(current):
            os.mkdir(current)
    return safe_room_path(folder, rel)


def copy_verified(source: BinaryIO, target_dir: Path, sha256: str, size: int) -> Path:
    """Copy `source` into a fresh `.signal-part-*` temp in `target_dir`, checking its hash.

    Raises:
        PlaceRefused: the bytes don't hash to `sha256` or aren't `size` long (temp removed).
        OSError: the temp can't be written (temp removed).
    """
    temp = target_dir / f"{TEMP_PREFIX}{secrets.token_hex(8)}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    digest, total = hashlib.sha256(), 0
    handle = os.fdopen(os.open(temp, flags, 0o644), "wb")
    try:
        with handle:
            while block := source.read(HASH_CHUNK):
                handle.write(block)
                digest.update(block)
                total += len(block)
            handle.flush()
            os.fsync(handle.fileno())
        if digest.hexdigest() != sha256 or total != size:
            raise PlaceRefused("the downloaded bytes don't match the file")
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    return temp


def mark_from_web(path: Path) -> None:
    """Write the Windows Mark of the Web on `path`; best effort (a failure is only logged)."""
    if sys.platform != "win32":
        return
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="ascii", newline="") as stream:
            stream.write(_ZONE_DATA)
    except OSError as error:
        log.info("transfer: can't mark %s as from the web: %s", path.name, error)


def has_space(folder: Path, needed: int) -> bool:
    """True when `folder`'s disk has `needed` bytes free plus the 5 GiB reserve."""
    return shutil.disk_usage(folder).free >= needed + DISK_RESERVE_BYTES


def remove_old_temps(folder: Path) -> None:
    """Delete our temps more than a day old (a crash mid-copy leaves one) in `folder` and below.

    Links and reparse points are neither followed nor removed. What can't be read or removed is
    logged and left.
    """
    pending, oldest = [folder], time.time() - TEMP_MAX_AGE_S
    while pending:
        pending += _sweep(pending.pop(), oldest)


def _sweep(folder: Path, oldest: float) -> list[Path]:
    """Remove `folder`'s temps last written before `oldest`; returns its real subfolders."""
    below: list[Path] = []
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                st = entry.stat(follow_symlinks=False)
                if is_link_or_reparse(st):
                    continue
                if stat.S_ISDIR(st.st_mode):
                    below.append(Path(entry.path))
                elif _TEMP_NAME.fullmatch(entry.name) and st.st_mtime < oldest:
                    os.unlink(entry.path)
    except OSError as error:
        log.info("transfer: can't clear old temps in %s: %s", folder.name, error)
    return below
