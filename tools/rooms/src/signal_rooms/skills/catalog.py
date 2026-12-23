"""Which skills a room holds, from the manifest and our sync record. Pure.

Part of skills/. A skill is what the manifest says, not what a folder walk finds: a stray local
file that never synced isn't part of it and can't reach a run.
"""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from signal_rooms.files import FileVersion, ManifestEntry, SyncRecord
from signal_rooms.skills.model import (
    MAX_FILES,
    MAX_TOTAL_BYTES,
    NAME_PATTERN,
    SKILL_FILE,
    SKILLS_DIR,
    digest_of,
    dot_name,
)


@dataclass(frozen=True)
class SkillEntry:
    """One live file of a skill: its path inside the skill, the version and our record."""

    path: str
    version: FileVersion
    record: SyncRecord | None
    conflict: bool

    @property
    def synced(self) -> bool:
        """True when our copy is the current version."""
        return self.record is not None and self.record.sha256 == self.version.sha256


@dataclass(frozen=True)
class RoomSkill:
    """One skill. `problem` is (code, words) when it can't be reviewed or approved."""

    name: str
    digest: str
    files: tuple[SkillEntry, ...]
    problem: tuple[str, str] | None

    @property
    def total_bytes(self) -> int:
        """The size of every file added up (from the manifest)."""
        return sum(entry.version.size for entry in self.files)


def _problem(name: str, files: tuple[SkillEntry, ...]) -> tuple[str, str] | None:
    """The first thing wrong with the skill, or None."""
    if not NAME_PATTERN.fullmatch(name):
        return "bad_name", "A skill name is 1 to 64 of a-z, 0-9 and -, not starting with -."
    if dot_name(entry.path for entry in files):
        # No path: a member chose it, and these words are printed outside the untrusted frame.
        return "dot_name", (
            "This skill holds a file or folder whose name starts with a dot. "
            "A skill can't hold hidden files or folders."
        )
    if len(files) > MAX_FILES or sum(e.version.size for e in files) > MAX_TOTAL_BYTES:
        limit = f"{MAX_FILES} files and {MAX_TOTAL_BYTES >> 20} MB"
        return "too_big", f"A skill can hold at most {limit}."
    if all(entry.path != SKILL_FILE for entry in files):
        return "no_skill_file", f"There is no {SKILL_FILE} at the top of this skill."
    if any(entry.conflict for entry in files):
        return "conflict", "A file of this skill has a conflict. Resolve it first."
    if not all(entry.synced for entry in files):
        return "not_synced", "This skill isn't fully synced yet."
    return None


def room_skills(
    manifest: Mapping[str, ManifestEntry], records: Mapping[str, SyncRecord]
) -> dict[str, RoomSkill]:
    """The skills by name. `manifest` and `records` are both by path key."""
    grouped: dict[str, list[SkillEntry]] = defaultdict(list)
    for key, entry in manifest.items():
        parts = key.split("/")
        if entry.deleted or len(parts) < 3 or parts[0] != SKILLS_DIR:
            continue
        inside = "/".join(entry.current.path.split("/")[2:])
        item = SkillEntry(inside, entry.current, records.get(key), entry.conflict)
        grouped[parts[1]].append(item)
    skills = {}
    for name, entries in sorted(grouped.items()):
        files = tuple(sorted(entries, key=lambda e: e.path))
        digest = digest_of((e.path, e.version.sha256) for e in files)
        skills[name] = RoomSkill(name, digest, files, _problem(name, files))
    return skills
