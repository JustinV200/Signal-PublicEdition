"""`.state/rooms-ui.json`: what the Rooms page remembers on this install (contract Q6, Q24)."""

import asyncio
import json
import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_jsonstate import StateFileError, read_bytes_retrying, write_json_atomic

from signal_console.rooms.ids import is_hex
from signal_console.rooms.log_once import LogOnce

UI_FILE = "rooms-ui.json"
FILE_VERSION = 1
# RoomsUi field -> the file's key.
_KEYS = {
    "last_room": "lastRoom",
    "email": "email",
    "email_consented_at": "emailConsentedAt",
    "relay_limits": "relayLimits",
}

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class RoomsUi:
    """The saved values; each is None when unset.

    Attributes:
        last_room: The last room opened (64 hex).
        email: The email typed for sync notices.
        email_consented_at: When that was agreed to (ISO time).
        relay_limits: The member relay limits last saved here (camelCase).
    """

    last_room: str | None = None
    email: str | None = None
    email_consented_at: str | None = None
    relay_limits: dict[str, Any] | None = None


class RoomsUiState:
    """Reads and updates the file; one writer at a time."""

    def __init__(self, path: Path) -> None:
        self._path = path
        # A thread lock: a cancelled update's thread keeps writing, and must keep the lock.
        self._lock = threading.Lock()
        self._trouble = LogOnce(log)

    async def read(self) -> RoomsUi:
        """The saved values; unset when the file is missing or a value in it is odd.

        Raises:
            OSError: The file is there but couldn't be read. Its text can hold a local path,
                so never show it.
        """
        return _ui(await asyncio.to_thread(self._load))

    async def update(self, **changes: Any) -> RoomsUi:
        """Save the named RoomsUi fields, keeping the rest.

        Raises:
            TypeError: A name that isn't a RoomsUi field.
            OSError: The file couldn't be read or written; it is left as it was. Its text
                can hold a local path, so never show it.
        """
        unknown = changes.keys() - _KEYS.keys()
        if unknown:
            raise TypeError(f"not rooms UI fields: {sorted(unknown)}")
        return await asyncio.to_thread(self._save, changes)

    def _save(self, changes: dict[str, Any]) -> RoomsUi:
        with self._lock:
            saved = self._load()
            saved.update({_KEYS[name]: value for name, value in changes.items()})
            try:
                write_json_atomic(self._path, saved)
            except StateFileError as error:
                raise OSError(str(error)) from error
            return _ui(saved)

    def _load(self) -> dict[str, Any]:
        """The file's object; a missing or odd file is an empty one (OSError if unreadable)."""
        try:
            saved = json.loads(read_bytes_retrying(self._path))
        except (FileNotFoundError, ValueError, RecursionError):  # the last: nested too deep
            saved = None
        except OSError as error:
            self._trouble.warn(f"can't read {self._path.name}: {type(error).__name__}")
            raise
        self._trouble.clear()
        if not isinstance(saved, dict) or saved.get("v") != FILE_VERSION:
            return {"v": FILE_VERSION}
        return saved


def _ui(saved: dict[str, Any]) -> RoomsUi:
    last_room, email, consented, limits = (saved.get(key) for key in _KEYS.values())
    return RoomsUi(
        last_room if is_hex(last_room, 64) else None,
        email if isinstance(email, str) else None,
        consented if isinstance(consented, str) else None,
        limits if isinstance(limits, dict) else None,
    )
