"""jobhunt notes: the owner's append-only run notes. Import from here only."""

from jobhunt_tool.notes.store import Note, NotesError, add_note, read_notes, remove_note

__all__ = ["Note", "NotesError", "add_note", "read_notes", "remove_note"]
