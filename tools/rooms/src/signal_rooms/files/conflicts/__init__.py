"""signal_rooms.files.conflicts: who wins a path, the copies of the losers, and kept bytes."""

from signal_rooms.files.conflicts.copies import copy_path, is_retired_copy, with_copies
from signal_rooms.files.conflicts.replaced import keep_replaced
from signal_rooms.files.conflicts.rule import Settled, settle

__all__ = [
    "Settled",
    "copy_path",
    "is_retired_copy",
    "keep_replaced",
    "settle",
    "with_copies",
]
