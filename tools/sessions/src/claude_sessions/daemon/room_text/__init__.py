"""Public API of daemon.room_text: who gets marked by room text, and what is withheld.

See README.md for the contract every reader of `room_mark` follows.
"""

from claude_sessions.daemon.room_text.rules import (
    TextOrigin,
    find_sender,
    incoming_mark,
    read_mark,
    refuse_to_main,
    spreads,
)
from claude_sessions.daemon.room_text.table import RoomTable
from claude_sessions.daemon.room_text.withhold import (
    SAFE_IF_MARKED_LATER,
    SAFE_KEYS,
    WITHHELD,
    is_hidden_from,
    withhold,
)

__all__ = [
    "SAFE_IF_MARKED_LATER",
    "SAFE_KEYS",
    "WITHHELD",
    "RoomTable",
    "TextOrigin",
    "find_sender",
    "incoming_mark",
    "is_hidden_from",
    "read_mark",
    "refuse_to_main",
    "spreads",
    "withhold",
]
