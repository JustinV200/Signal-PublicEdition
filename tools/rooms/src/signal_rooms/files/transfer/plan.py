"""The pure decision per path: what the disk should do to follow the room's manifest.

Part of files/transfer. `plan_room` looks at the manifest and our sync records and lists the
steps, in the order they must run: renames first (so a renamed file keeps its bytes), then
repoints, then places (conflict copies, then small files first so a small edit isn't stuck behind
a big file), and removes last (so a rename's old path is still there to copy from).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

from signal_rooms.files import FileVersion, ManifestEntry, SyncRecord

Action = Literal["rename", "repoint", "place", "remove"]
_ORDER = {"rename": 0, "repoint": 1, "place": 2, "remove": 3}


@dataclass(frozen=True)
class Step:
    """One thing to do for a path key. `version` is None for a remove."""

    action: Action
    key: str
    version: FileVersion | None
    record: SyncRecord | None

    @property
    def token(self) -> str:
        """What its retries are kept under: the version's item, or the path key for a remove."""
        return self.version.item if self.version else self.key


def _step_for(key: str, entry: ManifestEntry, record: SyncRecord | None) -> Step | None:
    """The step this key needs, or None when the disk already follows the manifest. A conflict
    needs no care here: place.py keeps a losing version's bytes until its copy is on disk."""
    current = entry.current
    if entry.deleted:
        return Step("remove", key, None, record) if record else None
    if record is None or record.sha256 != current.sha256:
        return Step("place", key, current, record)
    # Only the file's own name is renamed; folders keep the spelling they have on disk.
    if record.path.rsplit("/", 1)[-1] != current.path.rsplit("/", 1)[-1]:
        return Step("rename", key, current, record)
    if record.version != current.item:
        return Step("repoint", key, current, record)
    return None


def plan_room(
    manifest: Mapping[str, ManifestEntry],
    records: Mapping[str, SyncRecord],
    retired: frozenset[str] = frozenset(),
) -> list[Step]:
    """Every step needed, ordered rename, repoint, place (conflict copies first, so the bytes a
    path is about to lose are elsewhere; then smallest first), remove. `retired` are the keys of
    conflict copies the room no longer has."""
    steps = [
        step
        for key, entry in manifest.items()
        if (step := _step_for(key, entry, records.get(key))) is not None
    ]
    steps += [
        Step("remove", key, None, records[key])
        for key in retired
        if key in records and key not in manifest
    ]

    def order(step: Step) -> tuple:
        entry = manifest.get(step.key)
        original = entry is None or entry.copy_of is None
        return _ORDER[step.action], original, step.version.size if step.version else 0, step.key

    return sorted(steps, key=order)
