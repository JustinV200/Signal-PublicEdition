"""signal_rooms.code.conflicts: early conflict detection between WIP snapshots and main."""

from signal_rooms.code.conflicts.check import check_conflicts
from signal_rooms.code.conflicts.model import ConflictError, ConflictWarning
from signal_rooms.code.conflicts.text import warning_text

__all__ = ["ConflictError", "ConflictWarning", "check_conflicts", "warning_text"]
