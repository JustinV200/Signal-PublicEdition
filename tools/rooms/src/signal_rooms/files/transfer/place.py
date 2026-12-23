"""The four disk steps that make the room folder follow the manifest.

Part of files/transfer. Each runs under `FileSync.lock` (so the scanner can't scan half way
through), checks the room still wants it, checks no local change is in the way, writes only through
`safe_room_path` paths, and then tells the sync record what really is on disk. A local edit is
never overwritten: a step that finds one raises `PlaceRefused` and the scanner posts the edit.
The record always gets a stat taken before the step's last move, never after it: an edit made
right after the move then differs from the record, so the scanner sees it.
"""

import os
import stat
import time
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import replace
from pathlib import Path

from signal_rooms.files import (
    FilePathError,
    FileSync,
    FileVersion,
    ManifestEntry,
    RoomContent,
    SyncRecord,
    SyncState,
    safe_room_path,
)
from signal_rooms.files.conflicts import keep_replaced
from signal_rooms.files.room_paths import is_link_or_reparse
from signal_rooms.files.transfer.disk import (
    PlaceRefused,
    copy_verified,
    disk_rel,
    has_space,
    make_parents,
    mark_from_web,
    matches_record,
)

MOVED_ON = "the room moved on to a newer version"
LOCAL_CHANGE = "a local change is waiting to sync"
NO_SPACE = "waiting for disk space: 5 GB always stays free"
KEEPING = "keeping the other version first"


@contextmanager
def _refusals() -> Iterator[None]:
    """Turn a refused path into a PlaceRefused in words."""
    try:
        yield
    except FilePathError as error:
        raise PlaceRefused(str(error)) from error


def _check_current(
    sync: FileSync, content: RoomContent, version: FileVersion
) -> dict[str, ManifestEntry]:
    """The version must still be the manifest's current one; returns the manifest."""
    manifest = sync.manifest(content)
    entry = manifest.get(version.key)
    if entry is None or entry.current.item != version.item:
        raise PlaceRefused(MOVED_ON)
    return manifest


def check_saved(manifest: dict[str, ManifestEntry], state: SyncState, key: str) -> None:
    """Before our bytes at `key` are replaced or removed: if a conflict copy elsewhere holds the
    same content, that copy must be on our disk already. So a losing version never leaves a disk
    before its copy is on it, also for an edit of ours posted after the plan.

    Raises:
        PlaceRefused: the copy isn't here yet.
    """
    record = state.get(key)
    if record is None:
        return
    ours = (record.sha256, record.size)
    for other_key, entry in manifest.items():
        current = entry.current
        if entry.copy_of is None or other_key == key or (current.sha256, current.size) != ours:
            continue
        other = state.get(other_key)
        if other is None or (other.sha256, other.size) != ours:
            raise PlaceRefused(KEEPING)


def _check_clear(target: Path, record: SyncRecord | None) -> os.stat_result | None:
    """Nothing but our own synced copy may be at `target`; returns the lstat accepted (None only
    when there is no record and nothing there)."""
    try:
        accepted = os.lstat(target)  # before the check, so it is never newer than what passed
    except OSError:
        accepted = None
    if matches_record(target, record) and (accepted is None) == (record is None):
        return accepted
    in_the_way = os.path.lexists(target) and stat.S_ISDIR(os.lstat(target).st_mode)
    raise PlaceRefused("a folder is in the way" if in_the_way else LOCAL_CHANGE)


def _clear_empty_folder(target: Path) -> None:
    """Remove an empty real folder where a new file goes (deleting its files leaves it behind).
    One that holds anything, or a link, stays and is refused."""
    with suppress(OSError):
        st = os.lstat(target)
        if stat.S_ISDIR(st.st_mode) and not is_link_or_reparse(st):
            os.rmdir(target)  # fails on a folder that isn't empty


def _swap_in(
    sync: FileSync, temp: Path, rel: str, record: SyncRecord | None, checked: os.stat_result
) -> None:
    """Replace `rel` with `temp`, if `temp` is still the file `checked` saw and no edit has
    reached the target meanwhile (the copy can take a while). What was there is kept."""
    target = safe_room_path(sync.folder, rel)  # a last look right before the swap
    _check_clear(target, record)
    now = os.lstat(temp)
    if (now.st_size, now.st_mtime_ns) != (checked.st_size, checked.st_mtime_ns):
        raise PlaceRefused("the downloaded file changed before it was placed")
    if record is not None:
        keep_replaced(sync.state.folder, target, record.sha256, time.time())
        _check_clear(target, record)  # keeping a copy can take a while too
    os.replace(temp, target)  # keeps the mtime, so `checked` describes the placed file


def place_version(sync: FileSync, content: RoomContent, version: FileVersion, source: Path) -> None:
    """Put the verified bytes in `source` at the version's path and record them as synced.

    Raises:
        PlaceRefused: the room moved on, a local change or folder is in the way, the path is
            refused, there is no room on the disk, or the bytes don't match.
        OSError: the disk write failed.
    """
    with sync.lock, _refusals():
        manifest = _check_current(sync, content, version)
        if not has_space(sync.folder, version.size):
            raise PlaceRefused(NO_SPACE)
        record = sync.state.get(version.key)
        if record is not None and record.sha256 != version.sha256:
            check_saved(manifest, sync.state, version.key)
        rel = disk_rel(sync.folder, version.path)
        target = make_parents(sync.folder, rel)
        if record is None:
            _clear_empty_folder(target)
        _check_clear(target, record)
        with open(source, "rb") as handle:
            temp = copy_verified(handle, target.parent, version.sha256 or "", version.size)
        try:
            mark_from_web(temp)  # changes the mtime on Windows, so before the stat
            checked = os.lstat(temp)
            _swap_in(sync, temp, rel, record, checked)
        finally:
            temp.unlink(missing_ok=True)
        placed = replace(version, path=disk_rel(sync.folder, version.path))
        sync.record_placed(placed, checked)


def rename_in_place(sync: FileSync, content: RoomContent, version: FileVersion) -> None:
    """Rename our file to the version's spelling (same key, so only case differs).

    A folder whose case differs is left alone; the record takes the on-disk spelling.
    """
    with sync.lock, _refusals():
        _check_current(sync, content, version)
        record = sync.state.get(version.key)
        if record is None:
            raise PlaceRefused(MOVED_ON)
        old = safe_room_path(sync.folder, record.path)
        accepted = _check_clear(old, record)
        folder_part, _, _ = record.path.rpartition("/")
        new_rel = "/".join(filter(None, (folder_part, version.path.rsplit("/", 1)[-1])))
        new = safe_room_path(sync.folder, new_rel)
        if str(new) != str(old):
            # On a case-sensitive disk `new` may be a different, untracked file: never replace it.
            if os.path.lexists(new) and not os.path.samestat(os.lstat(old), os.lstat(new)):
                raise PlaceRefused(LOCAL_CHANGE)
            os.rename(old, new)
        placed = replace(version, path=disk_rel(sync.folder, new_rel))
        sync.record_placed(placed, accepted)  # a rename keeps size and mtime


def repoint(sync: FileSync, content: RoomContent, version: FileVersion) -> None:
    """Record our copy (same content) under the current item, so our next edit's base is right."""
    with sync.lock, _refusals():
        _check_current(sync, content, version)
        record = sync.state.get(version.key)
        if record is None or record.sha256 != version.sha256:
            raise PlaceRefused(MOVED_ON)
        path = safe_room_path(sync.folder, record.path)
        accepted = _check_clear(path, record)
        sync.record_placed(replace(version, path=record.path), accepted)


def remove_path(sync: FileSync, content: RoomContent, key: str) -> None:
    """Delete our copy of a file the room deleted, or of a conflict copy it no longer has, only if
    we haven't edited it."""
    with sync.lock, _refusals():
        manifest = sync.manifest(content)
        entry = manifest.get(key)
        record = sync.state.get(key)
        gone = entry.deleted if entry else key in sync.retired_copies(content)
        if not gone:
            raise PlaceRefused(MOVED_ON)
        if record is None:
            return
        check_saved(manifest, sync.state, key)
        path = safe_room_path(sync.folder, record.path)
        if os.path.lexists(path):
            _check_clear(path, record)
            keep_replaced(sync.state.folder, path, record.sha256, time.time())
            _check_clear(path, record)
            os.unlink(path)
        sync.record_removed(key)
