"""The pure decision per path: what the scanner does about one file's state.

Part of files/. The sync record, not the manifest, decides what is a local edit. The base of a
new version is what THIS replica last had (the record), so an edit made on stale content shows
as a conflict (two heads) instead of silently overwriting a peer.
"""

from dataclasses import dataclass
from typing import Literal

from signal_rooms.files.manifest import ManifestEntry
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.files.version import MAX_BASES, FileVersion
from signal_rooms.files.walk import LocalFile

Action = Literal["none", "touch", "adopt", "post", "delete", "forget"]


@dataclass(frozen=True)
class Decision:
    """What to do (`base` is the version to record for adopt, the versions replaced otherwise):
    touch (refresh size/mtime), adopt (record the room's version, no post),
    post (sign a version), delete (sign a tombstone), forget (drop the record)."""

    action: Action
    base: tuple[str, ...] = ()


def replaces(
    record: SyncRecord | None,
    current: ManifestEntry | None,
    posting: tuple[str, int] | None = None,
) -> tuple[str, ...]:
    """What our version or delete replaces: the version we had (or the room's delete, when a file
    is made again), then every other head with the content we had or with `posting`, the (sha256,
    size) we are about to post. So two people who added one file get no copy after the first edit,
    and a losing text put back over the winner leaves no second copy of itself.
    """
    contents, first = {posting}, ()
    if record:
        contents.add((record.sha256, record.size))
        first = (record.version,)
    elif current and current.deleted:
        first = (current.current.item,)
    heads = () if current is None else current.heads
    same = (h.item for h in heads if h.item not in first and (h.sha256, h.size) in contents)
    return (*first, *same)[:MAX_BASES]


def decide_present(
    local: LocalFile, sha256: str, record: SyncRecord | None, current: ManifestEntry | None
) -> Decision:
    """The decision for a file on disk with content hash `sha256`."""
    if record and record.sha256 == sha256 and record.path == local.path:
        return Decision("touch")
    if record is None and current and not current.deleted and current.current.sha256 == sha256:
        return Decision("adopt", (current.current.item,))  # we already hold it
    # A case-only rename lands here: same sha, different path.
    return Decision("post", replaces(record, current, (sha256, local.size)))


def decide_found(
    sha256: str, current: ManifestEntry, history: list[FileVersion]
) -> Decision | None:
    """For a file that was in the folder before the record was: adopt the version with this
    content (a head first, else the newest older one), or None when the room never held it.

    An older copy adopted this way is not an edit: transfer then brings it up to date.
    """
    older = sorted(history, key=lambda version: (-version.ts, version.item))
    match = next((v for v in (*current.heads, *older) if v.sha256 == sha256), None)
    return Decision("adopt", (match.item,)) if match else None


def decide_unrecorded(
    sha256: str, record: SyncRecord, current: ManifestEntry | None, history: list[FileVersion]
) -> Decision | None:
    """A version we placed or posted right before a crash: adopt it, don't post it again.

    Never a losing head: that is the text a conflict copy shows, and putting it over the file is
    a person's choice, which must be posted.
    """
    heads = () if current is None else current.heads
    winner = () if current is None or current.deleted else (current.current,)
    next_ones = [v for v in history if record.version in v.base and v not in heads]
    match = next((v for v in (*winner, *next_ones) if v.sha256 == sha256), None)
    return Decision("adopt", (match.item,)) if match else None


def decide_absent(record: SyncRecord, current: ManifestEntry | None) -> Decision:
    """The decision for a recorded file that is gone from a folder we could list."""
    if current and current.deleted:
        return Decision("forget")
    return Decision("delete", replaces(record, current))
