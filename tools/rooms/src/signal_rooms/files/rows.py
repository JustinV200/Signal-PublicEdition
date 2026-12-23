"""The room's files as display rows: what the room holds next to what our disk last synced.

Part of files/. Pure; `FileSync.rows` calls it.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from signal_rooms.files.executable import is_executable
from signal_rooms.files.manifest import ManifestEntry
from signal_rooms.files.sync_state import SyncRecord

HELD_NOTE = "deleted here, waiting for your OK"


@dataclass(frozen=True)
class FileRow:
    """One file the room holds. `synced` means our disk matches the current version."""

    path: str
    size: int
    sha256: str
    version: str
    author: str
    ts: int
    synced: bool
    synced_at: int | None
    executable: bool
    conflict: bool
    note: str = ""


def file_rows(
    manifest: dict[str, ManifestEntry],
    records: Mapping[str, SyncRecord],
    held: frozenset[str] = frozenset(),
) -> list[FileRow]:
    """Rows for every entry that isn't deleted, sorted by key. `records` are our sync records by
    path key; `held` are the keys whose delete waits for an OK."""
    rows = []
    for key, entry in sorted(manifest.items()):
        if entry.deleted:
            continue
        current, record = entry.current, records.get(key)
        # Synced when we hold this exact item, or the same content under an older item.
        synced = record is not None and (
            record.version == current.item or record.sha256 == current.sha256
        )
        rows.append(
            FileRow(
                current.path,
                current.size,
                current.sha256 or "",
                current.item,
                current.author,
                current.ts,
                synced,
                record.synced_at if record else None,
                is_executable(current.path, current.exec),
                entry.conflict,
                HELD_NOTE if key in held else "",
            )
        )
    return rows
