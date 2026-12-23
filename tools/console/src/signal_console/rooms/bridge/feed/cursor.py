"""The feed cursor saved in .state/rooms-bridge.json, so activity rows go on after a restart.

Part of rooms/bridge.
"""

import asyncio
import json
from pathlib import Path

from signal_jsonstate import StateFileError, read_bytes_retrying, write_json_atomic

CURSOR_FILE = "rooms-bridge.json"
VERSION = 1
MAX_CURSOR_CHARS = 64  # the daemon takes no longer one


def is_cursor(value: object) -> bool:
    """Whether `value` could be a feed cursor (the daemon judges the rest)."""
    return isinstance(value, str) and 0 < len(value) <= MAX_CURSOR_CHARS


class CursorFile:
    """One server's saved cursor. Both calls run in a thread."""

    def __init__(self, path: Path) -> None:
        self._path = path

    async def load(self) -> str | None:
        """The saved cursor; None with no file or odd contents.

        Raises:
            OSError: The file is there and can't be read.
        """
        return await asyncio.to_thread(self._load)

    async def save(self, cursor: str) -> None:
        """Replace the saved cursor.

        Raises:
            OSError: It couldn't be written; the old file is left whole.
        """
        try:
            await asyncio.to_thread(write_json_atomic, self._path, {"v": VERSION, "cursor": cursor})
        except StateFileError as error:
            raise OSError(str(error)) from error

    def _load(self) -> str | None:
        try:
            data = json.loads(read_bytes_retrying(self._path))
        except (FileNotFoundError, ValueError, RecursionError):
            return None
        if not isinstance(data, dict) or data.get("v") != VERSION:
            return None
        cursor = data.get("cursor")
        return cursor if is_cursor(cursor) else None
