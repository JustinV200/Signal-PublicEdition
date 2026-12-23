"""Put a frozen copy in the room folder and post it, if it may still leave.

Part of code/share. The gate (mode, setting, sharing rules) and the move and post happen under
`FileSync.lock`, so the scanner never sees the file unposted. Nothing is ever overwritten.
"""

import logging
import os
from pathlib import Path

from signal_rooms.choices import agreed, read_choices
from signal_rooms.code.share.model import Share, ShareError
from signal_rooms.code.share.source import check_rules, load_repos
from signal_rooms.content import ItemError
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.files import (
    FILE_VERSION,
    FilePathError,
    FileSync,
    check_rel_path,
    parse_version,
    safe_room_path,
    version_fields,
)
from signal_rooms.files.transfer import PlaceRefused, copy_verified, make_parents
from signal_rooms.identity import fingerprint
from signal_rooms.store import StoreError

log = logging.getLogger(__name__)

SHARED_FOLDER = "shared"  # as events/sources/shared_files.py looks for it
NEEDS_FULL_TRUST = "Sharing files needs Full trust."
SHARING_OFF = "File sharing is off for this room."
CANT_PLACE = "Couldn't put the file in the room folder"


def read_setting(context: DaemonContext, room: str) -> str:
    """The room's file_sharing choice as it counts now (`on`, `ask` or `off`).

    Raises:
        ShareError: the settings can't be read.
    """
    try:
        with agreed(context.components.get("sync"), room) as agreement:
            return read_choices(context.state_dir, room, agreement).file_sharing
    except StoreError as error:
        log.warning("share: %s", error)
        raise ShareError("Couldn't read this room's settings.") from error


def place(
    context: DaemonContext, room: str, share: Share, data: Path, sha256: str, approved: bool
) -> tuple[str, str]:
    """Copy `data` to the member's shared folder and post it; returns (path, version hash).

    `sha256` is the one approved: other bytes can't pass. `approved` is the owner's yes.

    Raises:
        ShareError: the gate refuses, something is in the way, or the room won't take it.
    """
    sync = context.component("files").for_room(room)
    open_room = context.component("sync").rooms.get(room)
    if sync is None or open_room is None:
        raise ShareError("That room isn't ready.")
    folder = fingerprint(bytes.fromhex(open_room.own_key))
    rel = f"{SHARED_FOLDER}/{folder}/{share.name}"
    try:
        target = make_parents(sync.folder, check_rel_path(rel))
        with open(data, "rb") as handle:
            temp = copy_verified(handle, target.parent, sha256, share.size)
    except FilePathError as error:
        # For example a file another member posted under the name `shared`.
        raise ShareError(f"{CANT_PLACE}: {error}. Delete what is in the way.") from error
    except (PlaceRefused, OSError) as error:
        log.warning("share: %s", error)
        raise ShareError(f"{CANT_PLACE}.") from error
    try:
        saved = os.lstat(temp)
        with sync.lock:
            _gate(context, room, share, approved)
            version = _move_and_post(context, sync, temp, (rel, sha256, share, saved))
    except (FilePathError, OSError) as error:
        log.warning("share: %s", error)
        raise ShareError(f"{CANT_PLACE}.") from error
    finally:
        temp.unlink(missing_ok=True)
    return rel, version


def _gate(context: DaemonContext, room: str, share: Share, approved: bool) -> None:
    """Refuse unless mode, setting and sharing rules allow it right now."""
    content = context.component("room_content")
    if not content.can_post(room, FILE_VERSION):
        raise ShareError(content.held_words(room) or NEEDS_FULL_TRUST)
    setting = read_setting(context, room)
    if setting == "off":
        raise ShareError(SHARING_OFF)
    if setting != "on" and not approved:
        raise ShareError("File sharing now asks first. Share the file again.")
    check_rules(load_repos(context, room), share.repo, share.branch, share.source)


def _move_and_post(context: DaemonContext, sync: FileSync, temp: Path, what: tuple) -> str:
    """Move the temp into place and post it; `what` is (rel, sha256, share, the temp's stat).
    The caller holds `sync.lock`."""
    rel, sha256, share, saved = what
    target = safe_room_path(sync.folder, rel)
    now = os.lstat(temp)
    seen = (saved.st_dev, saved.st_ino, saved.st_size, saved.st_mtime_ns)
    if (now.st_dev, now.st_ino, now.st_size, now.st_mtime_ns) != seen:
        raise ShareError(f"{CANT_PLACE}: the copy changed.")
    _move_new(temp, target)
    fields = version_fields(rel, (sha256, share.size, False), base=(), agent=share.agent)
    try:
        record = context.component("room_content").post(sync.room_id, FILE_VERSION, fields)
    except (ItemError, OSError) as error:
        target.unlink(missing_ok=True)
        log.warning("share: can't post: %s", error)
        raise ShareError("The room didn't accept the file.") from error
    try:
        # The stat from before the move: a file changed since is never served under this hash.
        sync.record_placed(parse_version(record, fields), saved)
    except OSError as error:  # posted already: the next scan adopts it
        log.warning("share: can't record the placed file: %s", error)
    return record.hash


def _move_new(temp: Path, target: Path) -> None:
    """Rename `temp` to `target`, failing if anything is already there."""
    if os.name == "nt":
        os.rename(temp, target)  # Windows refuses an existing target
    else:
        os.link(temp, target)
        os.unlink(temp)
