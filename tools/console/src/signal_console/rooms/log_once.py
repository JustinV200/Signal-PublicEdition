"""One warning for a problem that is met on every poll, logged again only when it changes."""

import logging
import threading


def in_room(room: str | None) -> str:
    """Which room a log line is about, short enough to read; "" when about none."""
    return f" (room {room[:8]})" if room else ""


class LogOnce:
    """The last thing said about one source of trouble."""

    def __init__(self, log: logging.Logger) -> None:
        self._log = log
        self._said: str | None = None
        self._lock = threading.Lock()  # callers are worker threads

    def warn(self, message: str) -> None:
        """Log `message` unless it was the last one logged."""
        with self._lock:
            is_new, self._said = message != self._said, message
        if is_new:  # logged outside the lock, so a slow handler holds nobody up
            self._log.warning("%s", message)

    def clear(self) -> None:
        """The source works again, so the next trouble is logged."""
        with self._lock:
            self._said = None
