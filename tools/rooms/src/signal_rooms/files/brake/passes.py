"""The scanner's steps for recorded files that are gone from the folder.

Part of files/brake. `FileSync.tick` calls them under its lock: `forget_deleted` and
`name_blocker` before new files are posted, `post_due` after.
"""

from collections.abc import Callable
from typing import TYPE_CHECKING

from signal_rooms.files.brake.judge import Sighting
from signal_rooms.files.changes import decide_absent
from signal_rooms.files.manifest import ManifestEntry
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.files.walk import FolderScan
from signal_rooms.signing import SignedRecord

if TYPE_CHECKING:
    from signal_rooms.files.room_sync import FileSync, RoomContent


def _absent(sync: "FileSync", scan: FolderScan) -> list[tuple[str, SyncRecord]]:
    """Recorded files that are gone, but only from folders we could list."""
    return [
        (key, record)
        for key, record in sync.state.items()
        if key not in scan.files and not scan.hides(key)
    ]


def item_of(manifest: dict[str, ManifestEntry], key: str, record: SyncRecord) -> str:
    """The item a held delete stands for: the room's current one, or ours when the room no
    longer accepts any for the path. The scan and the yes must agree on this."""
    return manifest[key].current.item if key in manifest else record.version


def forget_deleted(sync: "FileSync", scan: FolderScan, manifest: dict[str, ManifestEntry]) -> None:
    """Drop the record of gone files that the room already deleted."""
    for key, record in _absent(sync, scan):
        if decide_absent(record, manifest.get(key)).action == "forget":
            sync.state.drop(key)


def name_blocker(sync: "FileSync", scan: FolderScan) -> Callable[[str], bool]:
    """A test for new files: does one take the name of a recorded file that is gone (a folder
    where the file was, or a file where its folder was)? Such a file waits for that delete."""
    gone = {key for key, _ in sync.state.items() if key not in scan.files}
    folders = {key[:end] for key in gone for end, char in enumerate(key) if char == "/"}

    def blocked(key: str) -> bool:
        parts = key.split("/")
        return key in folders or any("/".join(parts[:end]) in gone for end in range(1, len(parts)))

    return blocked


def post_due(
    sync: "FileSync",
    scan: FolderScan,
    room: tuple[dict[str, ManifestEntry], frozenset[str]],
    content: "RoomContent",
) -> list[SignedRecord]:
    """Post the deletes the brake lets through. `room` is (the manifest, the keys that were
    recorded before this scan changed anything)."""
    manifest, known = room
    absent = {key: item_of(manifest, key, record) for key, record in _absent(sync, scan)}
    deleted = {key: entry.deleted for key, entry in manifest.items()}
    seen = Sighting(scan.files, dict(sync.state.items()), absent, known, deleted)
    due = sync.brake.judge(seen)
    posted: list[SignedRecord] = []
    sent: set[str] = set()
    for key in due:
        if records := sync.post_delete(key, content, manifest.get(key)):
            posted += records
            sent.add(key)
    sync.brake.posted(sent)
    sync.state.brake = sync.brake.memo
    return posted
