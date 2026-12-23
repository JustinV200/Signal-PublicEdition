"""Read a room skill's bytes, only where they are exactly the versions the manifest names.

Part of skills/. Files are opened under the spelling our sync record has, with no links on the way.
"""

import hashlib
from pathlib import Path

from signal_rooms.files import FilePathError, open_regular
from signal_rooms.skills.catalog import RoomSkill, SkillEntry
from signal_rooms.skills.model import SkillFile, SkillRefused, SkillSnapshot


def _read(folder: Path, entry: SkillEntry) -> bytes | None:
    """The file's verified bytes, or None when our copy isn't the current version."""
    if not entry.synced:
        return None
    size = entry.version.size
    try:
        with open_regular(folder, entry.record.path) as handle:
            data = handle.read(size + 1)  # one byte over shows it grew
    except (OSError, FilePathError):
        return None
    if len(data) != size or hashlib.sha256(data).hexdigest() != entry.version.sha256:
        return None
    return data


def read_snapshot(folder: Path, skill: RoomSkill) -> SkillSnapshot:
    """Every file of `skill` from the room `folder`. Check the skill's caps first.

    Raises:
        SkillRefused: "not_synced" when any file is missing, linked or not the current version.
    """
    files = []
    for entry in skill.files:
        data = _read(folder, entry)
        if data is None:
            raise SkillRefused("not_synced", "This skill isn't fully synced yet.")
        files.append(SkillFile(entry.path, data))
    return SkillSnapshot(tuple(files))
