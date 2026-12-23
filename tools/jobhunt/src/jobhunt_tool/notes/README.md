# notes

The owner's run notes in `life/areas/job-search/run-notes.jsonl`: append-only, a removal is a tombstone line.

- Public API (`__init__.py`): `Note`, `NotesError`, `read_notes`, `add_note`, `remove_note`.
- Limits: 500 characters, 30 active notes, attachment names like `2026-12-15-resume.pdf` that exist in `attachments/`.
- A malformed line is skipped and counted, never fatal.
- Depends on: `paths`, `settings` (limits), the standard library.
