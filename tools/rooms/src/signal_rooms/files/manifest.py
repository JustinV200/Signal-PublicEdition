"""What the room holds: the accepted file versions folded into one entry per path key.

Part of files/. Pure functions: the result never depends on input order.
"""

import logging
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass

from signal_rooms.files.conflicts import is_retired_copy, with_copies
from signal_rooms.files.sync_state import SyncRecord
from signal_rooms.files.version import FileVersion, FileVersionError, parse_version
from signal_rooms.signing import SignedRecord

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ManifestEntry:
    """One path key: its current version and every head.

    `copy_of` is set on a conflict copy: the key of the file it came from. `conflict` is true on a
    copy and on a path that has one.
    """

    key: str
    current: FileVersion
    heads: tuple[FileVersion, ...]
    conflict: bool
    copy_of: str | None = None

    @property
    def deleted(self) -> bool:
        """True when the current version is a tombstone."""
        return self.current.deleted


def accepted_versions(pairs: Iterable[tuple[SignedRecord, Mapping]]) -> list[FileVersion]:
    """Parse (record, fields) pairs; items whose fields are refused are skipped and logged."""
    versions = []
    for record, fields in pairs:
        try:
            versions.append(parse_version(record, fields))
        except FileVersionError as error:
            log.warning("skipping file version %s: %s", record.hash, error)
    return versions


def build_manifest(versions: Iterable[FileVersion]) -> dict[str, ManifestEntry]:
    """The manifest by path key, conflict copies included (see files/conflicts)."""
    by_key: dict[str, list[FileVersion]] = defaultdict(list)
    for version in versions:
        by_key[version.key].append(version)
    settled, origins = with_copies(by_key)
    # A copy someone deleted is no longer a conflict.
    live = {key: origin for key, origin in origins.items() if not settled[key].current.deleted}
    conflicted = set(live.values())
    return {
        key: ManifestEntry(
            key,
            result.current,
            result.heads,
            key in live or key in conflicted,
            live.get(key),
        )
        for key, result in settled.items()
    }


def retired_keys(
    records: Mapping[str, SyncRecord], load: Callable[[], list[FileVersion]]
) -> frozenset[str]:
    """Keys in `records` that hold a conflict copy the manifest no longer has. `load` gives the
    accepted versions; with none loaded nothing is retired, so not knowing never removes a file."""
    # Every copy name holds the word, so most ticks end here without loading anything.
    held = [(key, record) for key, record in records.items() if "conflict" in key]
    if not held:
        return frozenset()
    versions = load()
    manifest = build_manifest(versions)
    return frozenset(
        key for key, record in held if key not in manifest and is_retired_copy(record, versions)
    )
