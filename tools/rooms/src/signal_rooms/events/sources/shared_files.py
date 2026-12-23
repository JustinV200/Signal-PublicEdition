"""Files an agent shared into the room, under its member's `shared/` folder.

Part of events/sources. The folder must be the signer's own, so nobody can put a share under
another member's name. Our own agents' shares are included.
"""

import logging
from collections.abc import Iterator

from signal_rooms.events.model import Found
from signal_rooms.events.sources.facts import RoomFacts
from signal_rooms.files import FileVersion, FileVersionError, parse_version
from signal_rooms.identity import fingerprint

log = logging.getLogger(__name__)

SHARED_FOLDER = "shared"
_MIN_PARTS = 3  # shared/<fingerprint>/<name>


def _versions(facts: RoomFacts) -> Iterator[FileVersion]:
    """The readable file versions; an unreadable one is logged once and then left alone."""
    pairs = facts.accepted("file_version")
    refused = facts.memory.refused_versions
    refused &= {record.hash for record, _ in pairs}  # forget items that are gone
    for record, fields in pairs:
        if record.hash in refused:
            continue
        try:
            yield parse_version(record, fields)
        except FileVersionError as error:
            refused.add(record.hash)
            log.warning("events: skipping file version %s: %s", record.hash, error)


def shared_files(facts: RoomFacts) -> list[Found]:
    """A `file_shared` per accepted agent version in the signer's own shared folder."""
    found = []
    for version in _versions(facts):
        if version.by != "agent" or version.deleted:
            continue
        parts = version.path.split("/")
        own_folder = fingerprint(bytes.fromhex(version.author))
        if len(parts) < _MIN_PARTS or parts[:2] != [SHARED_FOLDER, own_folder]:
            continue
        data = {
            "path": version.path,
            "size": version.size,
            "agent": version.agent,
            "version": version.item,
        }
        key = f"item:{version.item}"
        found.append(Found(key, "file_shared", version.author, version.ts, data))
    return found
