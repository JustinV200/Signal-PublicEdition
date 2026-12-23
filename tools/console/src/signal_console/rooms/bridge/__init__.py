"""Public API of signal_console.rooms.bridge: the rooms daemon's events, carried to the pages.

`serve` runs one `RoomsBridge` beside the other polls. See README.md.
"""

from signal_console.rooms.bridge.bridge import Clocks, RoomsBridge
from signal_console.rooms.bridge.feed import CURSOR_FILE

__all__ = ["CURSOR_FILE", "Clocks", "RoomsBridge"]
