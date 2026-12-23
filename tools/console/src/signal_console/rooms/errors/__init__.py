"""Public API of signal_console.rooms.errors: RoomsError and the daemon's refusals as errors."""

from signal_console.rooms.errors.model import (
    DAEMON_ERROR_WORDS,
    RoomsError,
    bad_request,
    daemon_down,
    daemon_error,
    daemon_timeout,
    is_dm,
    no_room,
    not_built,
)
from signal_console.rooms.errors.table import GONE_SHARE_WORDS, error_for, with_code

__all__ = [
    "DAEMON_ERROR_WORDS",
    "GONE_SHARE_WORDS",
    "RoomsError",
    "bad_request",
    "daemon_down",
    "daemon_error",
    "daemon_timeout",
    "error_for",
    "is_dm",
    "no_room",
    "not_built",
    "with_code",
]
