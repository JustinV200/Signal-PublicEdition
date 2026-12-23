"""signal_rooms.files: file versions, the room manifest and the room folder scanner."""

from signal_rooms.files.executable import has_exec_bit, is_executable
from signal_rooms.files.manifest import ManifestEntry, accepted_versions, build_manifest
from signal_rooms.files.reading import open_regular
from signal_rooms.files.room_paths import (
    FilePathError,
    check_rel_path,
    is_link_or_reparse,
    path_key,
    safe_room_path,
)
from signal_rooms.files.room_sync import FileSync, RoomContent
from signal_rooms.files.rows import FileRow
from signal_rooms.files.sync_state import SyncRecord, SyncState
from signal_rooms.files.version import (
    FILE_VERSION,
    FileVersion,
    FileVersionError,
    parse_version,
    tombstone_fields,
    version_fields,
)
from signal_rooms.files.walk import scan_folder

__all__ = [
    "FILE_VERSION",
    "FilePathError",
    "FileRow",
    "FileSync",
    "FileVersion",
    "FileVersionError",
    "ManifestEntry",
    "RoomContent",
    "SyncRecord",
    "SyncState",
    "accepted_versions",
    "build_manifest",
    "check_rel_path",
    "has_exec_bit",
    "is_executable",
    "is_link_or_reparse",
    "open_regular",
    "parse_version",
    "path_key",
    "safe_room_path",
    "scan_folder",
    "tombstone_fields",
    "version_fields",
]
