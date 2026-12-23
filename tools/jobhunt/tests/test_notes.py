"""Tests for the append-only notes file."""

from datetime import datetime

import pytest

from jobhunt_tool.notes import NotesError, add_note, read_notes, remove_note

NOW = datetime(2026, 12, 15, 14, 3, 5)


def test_notes_add_remove_and_read(tmp_path):
    path, attach = tmp_path / "notes.jsonl", tmp_path / "attachments"
    attach.mkdir()
    (attach / "2026-12-15-resume.pdf").write_bytes(b"%PDF-")
    first = add_note("one", None, NOW, path, attach)
    second = add_note("two", "2026-12-15-resume.pdf", NOW, path, attach)
    remove_note(first.id, NOW, path)
    with path.open("a", encoding="utf-8") as handle:
        handle.write("not json\n")
        handle.write('{"id": "n-ffffffff", "at": "x", "removed": true}\n')  # unknown id: ignored
    notes, unreadable = read_notes(path)
    assert [n.id for n in notes] == [second.id]
    assert notes[0].file == "2026-12-15-resume.pdf"
    assert unreadable == 1

    refused = [
        lambda: remove_note(first.id, NOW, path),  # already removed
        lambda: remove_note("n-00000000", NOW, path),  # unknown
        lambda: add_note("x" * 501, None, NOW, path, attach),
        lambda: add_note("   ", None, NOW, path, attach),
        lambda: add_note("bad\x07bell", None, NOW, path, attach),
        lambda: add_note("ok", "2026-12-15-missing.pdf", NOW, path, attach),
        lambda: add_note("ok", "../2026-12-15-resume.pdf", NOW, path, attach),
        lambda: add_note("ok", "resume.pdf", NOW, path, attach),
    ]
    for attempt in refused:
        with pytest.raises(NotesError):
            attempt()
    assert [n.id for n in read_notes(path)[0]] == [second.id]

    limit = tmp_path / "limit.jsonl"
    for i in range(30):
        add_note(f"n{i}", None, NOW, limit)
    with pytest.raises(NotesError, match="remove an old note first"):
        add_note("one too many", None, NOW, limit)
