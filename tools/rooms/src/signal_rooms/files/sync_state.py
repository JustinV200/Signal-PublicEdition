"""The per-room local sync record: what each file looked like when we last posted or placed it.

Part of files/. It decides what counts as a local edit, so the scanner never re-signs content
it placed itself. File: `<state_dir>/rooms/<id>/files.json`. The owner (`FileSync.lock`)
serialises use; only `snapshot` may be called without it.

The records describe one folder during one membership (`claim`). A missing record says "we never
had this file"; a record with no file says "the person deleted it", so records must never outlive
the folder or membership they were made in.
"""

import json
import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from signal_rooms.checks import CheckError, check_object, hex_field, int_field, text_field
from signal_rooms.files.room_paths import (
    MAX_PATH_CHARS,
    FilePathError,
    check_rel_path,
    is_under,
    path_key,
)
from signal_rooms.owner_only import read_text, write_json_atomic

log = logging.getLogger(__name__)
STATE_VERSION = 1
# Real mtimes are ~1.7e18 ns, past int_field's default 2^53 cap; disks hold up to 2^63-1.
MAX_MTIME_NS = 2**63 - 1
_ENTRY = {
    "path": text_field(MAX_PATH_CHARS),
    "sha256": hex_field(),
    "size": int_field(0),
    "mtime_ns": int_field(0, MAX_MTIME_NS),
    "version": hex_field(),
    "synced_at": int_field(0),
}


@dataclass(frozen=True)
class SyncRecord:
    """A file as last synced. `version` is the item hash we posted or placed."""

    path: str
    sha256: str
    size: int
    mtime_ns: int
    version: str
    synced_at: int


@dataclass(frozen=True)
class BrakeMemo:
    """What the delete brake keeps across restarts: the keys of the files that were in the room
    when files began to go missing (and still are), and the keys held. `damaged` means the saved
    values couldn't be read."""

    baseline: frozenset[str] | None = None
    held: frozenset[str] = frozenset()
    damaged: bool = False


def _keys(value: object) -> frozenset[str] | None:
    """A saved list of path keys, or None when it isn't one."""
    if isinstance(value, list) and all(isinstance(key, str) for key in value):
        return frozenset(value)
    return None


class SyncState:
    """The records by path key, loaded from and saved to one JSON file."""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._records: dict[str, SyncRecord] = {}
        # held for a moment: lets snapshot() run beside the owner's changes
        self._copying = threading.Lock()
        self._dirty = False
        self._folder: str | None = None
        self._admission: str | None = None
        # Files already on disk when the record started fresh and not yet matched to the room's
        # history; None until the first scan of a fresh record has listed them.
        self._unchecked: set[str] | None = None
        # Folders no scan has listed yet: their files are unchecked too, once they show.
        self._unlisted: set[str] = set()
        self._brake = BrakeMemo()

    @property
    def folder(self) -> Path:
        """The room's state folder, which holds this file."""
        return self._path.parent

    def load(self) -> None:
        """Read the file. Missing means empty; a bad file or entry is logged and skipped."""
        self._records = {}
        self._folder, self._admission, self._unchecked = None, None, None
        self._unlisted = set()
        self._brake = BrakeMemo()
        try:
            data = json.loads(read_text(self._path))
        except FileNotFoundError:
            return
        except (OSError, ValueError) as error:
            log.warning("can't read %s, starting empty: %s", self._path.name, error)
            return
        files = (
            data.get("files") if isinstance(data, dict) and data.get("v") == STATE_VERSION else None
        )
        if not isinstance(files, dict):
            log.warning("%s isn't version %d, starting empty", self._path.name, STATE_VERSION)
            return
        for entry in files.values():
            self._load_entry(entry)
        self._load_owner(data)
        self._load_brake(data)

    def _load_brake(self, data: dict) -> None:
        """The brake's fields; absent means nothing is missing or held. A damaged value is
        marked, so the brake errs towards holding."""
        baseline, held = data.get("baseline"), _keys(data.get("held", []))
        counted = None if baseline is None else _keys(baseline)
        damaged = held is None or (baseline is not None and counted is None)
        self._brake = BrakeMemo(counted, held or frozenset(), damaged)

    @property
    def brake(self) -> BrakeMemo:
        """The delete brake's saved values."""
        return self._brake

    @brake.setter
    def brake(self, memo: BrakeMemo) -> None:
        if memo != self._brake:
            self._brake = memo
            self._dirty = True

    def _load_owner(self, data: dict) -> None:
        """Whose record this is. Anything missing or malformed reads as nobody's."""
        folder, admission = data.get("folder"), data.get("admission")
        self._folder = folder if isinstance(folder, str) else None
        self._admission = admission if isinstance(admission, str) else None
        unchecked = data.get("unchecked")
        if isinstance(unchecked, list):
            self._unchecked = {key for key in unchecked if isinstance(key, str)}
        unlisted = data.get("unlisted")
        if isinstance(unlisted, list):
            self._unlisted = {key for key in unlisted if isinstance(key, str)}

    def is_stale(self, folder: str, admission: str) -> bool:
        """True when the records describe another folder or membership, or nobody's. The owner
        must `reset` before claiming it."""
        return (self._folder, self._admission) != (folder, admission)

    def is_from_another(self, admission: str | None) -> bool:
        """True when there are records and they weren't made in the membership `admission`."""
        return bool(self._records) and self._admission != admission

    def claim(
        self,
        folder: str,
        admission: str,
        present: set[str] | None = None,
        unlisted: tuple[str, ...] = (),
    ) -> None:
        """Tie the record to this folder and membership. `present` are the path keys a scan
        found on disk (None when there was no scan), `unlisted` the folders it couldn't list.
        """
        unchecked, waiting = self._unchecked, self._unlisted
        if present is not None:
            unchecked, waiting = self._to_match(present, unlisted)
        owner = (folder, admission, unchecked, waiting)
        if owner != (self._folder, self._admission, self._unchecked, self._unlisted):
            self._folder, self._admission, self._unchecked, self._unlisted = owner
            self._dirty = True

    def _to_match(self, present: set[str], unlisted: tuple[str, ...]) -> tuple[set, set]:
        """(files still to match, folders still to list) after a scan: a folder's files join the
        first time it is listed, and a file stays while its folder can't be listed again.
        """

        def hidden(key: str) -> bool:
            return any(is_under(key, folder) for folder in unlisted)

        if self._unchecked is None:
            return present - self._records.keys(), set(unlisted)
        listed = {folder for folder in self._unlisted if not hidden(folder)}
        found = {key for key in present if any(is_under(key, folder) for folder in listed)}
        unchecked = {key for key in self._unchecked if key in present or hidden(key)}
        deeper = {u for u in unlisted if any(is_under(u, folder) for folder in listed)}
        return unchecked | (found - self._records.keys()), (self._unlisted - listed) | deeper

    def reset(self) -> None:
        """Forget every record and whose it was."""
        if not self._records and self._folder is None and self._unchecked is None:
            return
        self._records = {}
        self._folder, self._admission, self._unchecked = None, None, None
        self._unlisted = set()
        self._brake = BrakeMemo()
        self._dirty = True

    def is_unchecked(self, key: str) -> bool:
        """True for a file that was there before the record was and hasn't been matched yet."""
        return self._unchecked is not None and key in self._unchecked

    def _load_entry(self, entry: object) -> None:
        """Keep one validated entry under its recomputed key."""
        try:
            fields = check_object(entry, _ENTRY, what="entry")
            check_rel_path(fields["path"])
        except (CheckError, FilePathError) as error:
            log.warning("skipping a bad sync record: %s", error)
            return
        self._records[path_key(fields["path"])] = SyncRecord(**fields)

    def get(self, key: str) -> SyncRecord | None:
        """The record for a path key, or None."""
        return self._records.get(key)

    def put(self, key: str, record: SyncRecord) -> None:
        """Set the record for a path key."""
        if self._unchecked is not None:
            self._unchecked.discard(key)
        if self._records.get(key) != record:
            with self._copying:
                self._records[key] = record
            self._dirty = True

    def drop(self, key: str) -> None:
        """Forget a path key."""
        with self._copying:
            dropped = self._records.pop(key, None)
        if dropped is not None:
            self._dirty = True

    def items(self) -> list[tuple[str, SyncRecord]]:
        """Every (key, record), sorted by key."""
        return sorted(self._records.items())

    def snapshot(self) -> dict[str, SyncRecord]:
        """A copy of the records by path key. Any thread may call it, without the owner's lock."""
        with self._copying:
            return dict(self._records)

    def save(self) -> None:
        """Write the file when something changed.

        Raises:
            OSError: it couldn't be written.
        """
        if not self._dirty:
            return
        files = {key: asdict(record) for key, record in self.items()}
        data = {
            "v": STATE_VERSION,
            "files": files,
            "folder": self._folder,
            "admission": self._admission,
            "unchecked": None if self._unchecked is None else sorted(self._unchecked),
            "unlisted": sorted(self._unlisted),
        }
        if self._brake.baseline is not None:
            data["baseline"] = sorted(self._brake.baseline)
        if self._brake.held:
            data["held"] = sorted(self._brake.held)
        if self._brake.damaged:
            data["baseline"] = "damaged"  # stays damaged until the brake has seen a scan
        write_json_atomic(self._path, data)
        self._dirty = False
