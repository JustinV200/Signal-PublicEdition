"""`<state_dir>/rooms/<id>/notes.json`: the notes of one room and how far we have read.

Part of room_notes/. Notes and cursor are saved in one write, so a crash loses at most one run's
answer. A damaged file is never overwritten.
"""

import json
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from signal_rooms.checks import is_hex, is_int
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.paths import room_state_dir

NOTES_FILE_NAME = "notes.json"
VERSION = 1
_FILE_KEYS = {"v", "notes", "next_id", "read", "mark", "runs"}
_NOTE_KEYS = {"id", "text", "sources", "at"}


class NotesBroken(Exception):  # noqa: N818 (names the outcome)
    """The notes file can't be read; it is left as it is."""


@dataclass(frozen=True)
class Note:
    """One note. `sources` are the keys that signed the lines it came from."""

    id: str
    text: str
    sources: tuple[str, ...]
    at: int


@dataclass(frozen=True)
class NotesData:
    """The file's content. `read` is author key -> highest aseq read, `mark` the newest Clear or
    Compact seen, `runs` the start times in the last 24 h."""

    notes: tuple[Note, ...] = ()
    next_id: int = 1
    read: Mapping[str, int] = field(default_factory=dict)
    mark: str | None = None
    runs: tuple[int, ...] = ()


def _note(row: Any) -> Note:
    if not isinstance(row, dict) or set(row) != _NOTE_KEYS:
        raise ValueError("a bad note")
    if not (
        isinstance(row["id"], str)
        and isinstance(row["text"], str)
        and isinstance(row["sources"], list)
        and all(is_hex(key) for key in row["sources"])
        and is_int(row["at"])
    ):
        raise ValueError("a bad note value")
    return Note(row["id"], row["text"], tuple(row["sources"]), row["at"])


def _parse(data: Any) -> NotesData:
    """Raises ValueError: any part has the wrong shape."""
    if not isinstance(data, dict) or set(data) != _FILE_KEYS or data["v"] != VERSION:
        raise ValueError("wrong keys or version")
    notes, read, runs, mark = data["notes"], data["read"], data["runs"], data["mark"]
    if not (
        isinstance(notes, list)
        and is_int(data["next_id"])
        and isinstance(read, dict)
        and all(is_hex(key) and is_int(aseq) for key, aseq in read.items())
        and (mark is None or is_hex(mark))
        and isinstance(runs, list)
        and all(is_int(at) for at in runs)
    ):
        raise ValueError("a bad value")
    return NotesData(tuple(map(_note, notes)), data["next_id"], read, mark, tuple(runs))


class NotesStore:
    """One room's notes file."""

    def __init__(self, state_dir: Path, room_id: str) -> None:
        """Raises ValueError: `room_id` isn't a room id."""
        self._path = room_state_dir(state_dir, room_id) / NOTES_FILE_NAME

    def load(self) -> NotesData:
        """The saved notes; empty when there is no file.

        Raises:
            NotesBroken: The file is there and can't be read.
        """
        try:
            return _parse(json.loads(read_text(self._path)))
        except FileNotFoundError:
            return NotesData()
        except (OSError, ValueError, RecursionError) as error:
            raise NotesBroken(f"can't read {self._path}: {error}") from error

    def save(self, data: NotesData) -> None:
        """Write `data`. Only call it after a `load` that worked.

        Raises:
            OSError: The file couldn't be written.
        """
        write_json_atomic(self._path, {"v": VERSION, **asdict(data)})
