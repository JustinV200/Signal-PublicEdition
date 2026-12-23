"""signal_rooms.presence: who is online, who is typing, and who has read what."""

from signal_rooms.presence.errors import PresenceError
from signal_rooms.presence.service import PresenceService
from signal_rooms.presence.view import room_view

__all__ = ["PresenceError", "PresenceService", "room_view"]
