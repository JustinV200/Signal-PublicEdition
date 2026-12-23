"""The owner's run notes: an append-only JSONL file where a removal is a later tombstone line."""

import json
import re
import secrets
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from jobhunt_tool.paths import ATTACH_DIR, NOTES_PATH
from jobhunt_tool.settings import MAX_NOTES, NOTE_CHARS

# Control characters other than a newline.
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")
_FILE_NAME = re.compile(r"^\d{4}-\d{2}-\d{2}-[A-Za-z0-9._-]{1,80}\.(pdf|docx|md|txt)$")


class NotesError(ValueError):
    """A note was refused; the words say why."""


@dataclass(frozen=True)
class Note:
    """One active note. `at` is local ISO time; `file` is an attachment name or None."""

    id: str
    at: str
    text: str
    file: str | None


def _scan(path: Path) -> tuple[list[Note], int, set[str]]:
    """(active notes in file order, unreadable line count, every id ever used)."""
    if not path.exists():
        return [], 0, set()
    adds: dict[str, Note] = {}
    removed: set[str] = set()
    unreadable = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            note_id, at = row["id"], row["at"]
            if row.get("removed") is True:
                removed.add(note_id)
                continue
            file = row.get("file")
            if not (isinstance(note_id, str) and isinstance(at, str)):
                raise TypeError
            if not isinstance(row["text"], str) or not (file is None or isinstance(file, str)):
                raise TypeError
            adds[note_id] = Note(note_id, at, row["text"], file)
        except (ValueError, KeyError, TypeError):
            unreadable += 1
    active = [note for note_id, note in adds.items() if note_id not in removed]
    return active, unreadable, set(adds) | removed


def read_notes(path: Path = NOTES_PATH) -> tuple[list[Note], int]:
    """(active notes newest first, count of lines that couldn't be read). No file means no notes."""
    active, unreadable, _ = _scan(path)
    return active[::-1], unreadable


def _append(path: Path, row: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # A hand-edited file may lack its final newline; don't glue the new row onto the last one.
    lead = ""
    if path.exists() and path.stat().st_size and not path.read_bytes().endswith(b"\n"):
        lead = "\n"
    with path.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(lead + json.dumps(row, ensure_ascii=False) + "\n")


def _check_text(text: str) -> str:
    text = text.strip()
    if not 1 <= len(text) <= NOTE_CHARS:
        raise NotesError(f"a note must be 1 to {NOTE_CHARS} characters")
    if _CONTROL.search(text):
        raise NotesError("a note can't hold control characters")
    return text


def _check_file(file: str | None, attach_dir: Path) -> None:
    if file is None:
        return
    if not _FILE_NAME.match(file) or not (attach_dir / file).is_file():
        raise NotesError(f"no attachment named '{file}'")


def add_note(
    text: str,
    file: str | None,
    now: datetime,
    path: Path = NOTES_PATH,
    attach_dir: Path = ATTACH_DIR,
) -> Note:
    """Append a note. Raises NotesError for bad text, a missing attachment, or 30 notes already."""
    text = _check_text(text)
    _check_file(file, attach_dir)
    active, _, used = _scan(path)
    if len(active) >= MAX_NOTES:
        raise NotesError(f"{MAX_NOTES} notes already: remove an old note first")
    note_id = "n-" + secrets.token_hex(4)
    while note_id in used:
        note_id = "n-" + secrets.token_hex(4)
    note = Note(note_id, now.isoformat(timespec="seconds"), text, file)
    _append(path, {"id": note.id, "at": note.at, "text": note.text, "file": note.file})
    return note


def remove_note(note_id: str, now: datetime, path: Path = NOTES_PATH) -> None:
    """Append a tombstone for an active note. Raises NotesError for an unknown or removed id."""
    active, _, _ = _scan(path)
    if note_id not in {note.id for note in active}:
        raise NotesError(f"no note '{note_id}'")
    _append(path, {"id": note_id, "at": now.isoformat(timespec="seconds"), "removed": True})
