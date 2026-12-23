"""What a daemon without a route says by not having it: the feature isn't there, so it's off.

Part of rooms/reads. Only for routes that arrive together with their feature. For any other,
no route means the console can't check.
"""

from signal_console.rooms.reads.calls import Answer

NO_REQUESTS = Answer({"requests": []})
NO_SHARES = Answer({"pending": []})
NO_FULL_AUTO = Answer({"room_full_auto": False})
NO_SUGGESTIONS = Answer({"suggestions": []})
NO_HELD_DELETES = Answer({"held": 0})
NO_FILES = Answer({"rows": []})

# Rooms we are out of. The daemon refuses most reads about them, and nothing is waiting there.
CLOSED = frozenset({"removed", "ended"})
