"""The restore hold: `<state_dir>/restore-hold.json`, which keeps restored rooms from posting.

A backup that brings the rooms keys back may be behind what we already signed, so posting at once
could reuse a number. tools/backup (and the tool that moves an identity) writes `{"v": 1}` before
it adds any rooms file. While that file exists, every room is held except those it lists as
released. The rest of the file is ours: {"v": 1, "released": [room], "seen": {room: [member key]}}.
Every call reads the file, so `rooms post-anyway` and the daemon agree. The file stays for good.
"""

import json
import logging
from pathlib import Path
from typing import Any

from signal_rooms.file_lock import file_lock
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.store.errors import StoreError

logger = logging.getLogger(__name__)

HOLD_FILE_NAME = "restore-hold.json"
LOCK_FILE_NAME = "restore-hold.lock"
HOLD_VERSION = 1
FIX = 'Replace its contents with {"v": 1}'
HELD_WORDS = (
    "This room was restored from a backup. It first has to catch up with at least one member who "
    "is online. It can post again once it has caught up with all of them, and files don't sync "
    "until then. If someone is gone for good, `rooms post-anyway {room_id}` works after that "
    "first catch-up."
)


class RestoreHold:
    """Which rooms are still held after a restore, and who each has caught up with."""

    def __init__(self, state_dir: Path) -> None:
        self._path = state_dir / HOLD_FILE_NAME
        self._lock_path = state_dir / LOCK_FILE_NAME
        self._is_warned = False

    def check(self) -> None:
        """Read the file strictly.

        Raises:
            StoreError: it can't be read; the message names it and says how to fix it.
        """
        self._read()

    def words(self, room_id: str) -> str:
        """Why the held room `room_id` can't post, for the user."""
        try:
            self.check()
        except StoreError as error:
            return f"Nothing can be posted in a room with other members: {error}"
        return HELD_WORDS.format(room_id=room_id)

    def is_released(self, room_id: str) -> bool:
        """True when there's no file or it lists the room. A file we can't read holds all."""
        data = self._read_or_hold()
        return data is None or room_id in data.get("released", [])

    def seen(self, room_id: str) -> frozenset[str]:
        """The members the room has caught up with; none without a readable file."""
        data = self._read_or_hold()
        return frozenset((data or {}).get("seen", {}).get(room_id, []))

    def mark_seen(self, room_id: str, member: str) -> None:
        """Note that the room caught up with `member`. Nothing without a file.

        Raises:
            StoreError: the file can't be read.
            OSError: it couldn't be locked or written.
        """
        self._change(room_id, member)

    def release(self, room_id: str) -> None:
        """Let the room post again. Nothing without a file.

        Raises:
            StoreError: the file can't be read.
            OSError: it couldn't be locked or written.
        """
        self._change(room_id, None)

    def _change(self, room_id: str, member: str | None) -> None:
        """Under the lock: add `member` to the room's seen, or with None release the room."""
        if self._read() is None:
            return
        with file_lock(self._lock_path):
            data = self._read()
            if data is None:
                return
            if member is None:
                items = data.setdefault("released", [])
                new = room_id
            else:
                items = data.setdefault("seen", {}).setdefault(room_id, [])
                new = member
            if new not in items:
                items.append(new)
                write_json_atomic(self._path, data)

    def _read_or_hold(self) -> dict[str, Any] | None:
        """`_read`, with a bad file read as "nothing released, nobody seen"."""
        try:
            return self._read()
        except StoreError as error:
            if not self._is_warned:  # asked at every post: say it once
                self._is_warned = True
                logger.warning("every room stays held: %s", error)
            return {}

    def _read(self) -> dict[str, Any] | None:
        """The file's data, or None when there is no file.

        Raises:
            StoreError: unreadable, another version or a bad field.
        """
        # Reading a missing file waits about 50 ms in case it is being replaced. Every post and
        # status asks, and only we replace it (after making the lock file), so skip the wait on an
        # install that was never restored.
        if not self._path.exists() and not self._lock_path.exists():
            return None
        try:
            # PowerShell 5.1's `-Encoding utf8` starts the file with a byte order mark.
            data = json.loads(read_text(self._path).removeprefix("\ufeff"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as error:
            raise StoreError(f"can't read {self._path}: {error}. {FIX}") from error
        if (
            not isinstance(data, dict)
            or type(data.get("v")) is not int
            or data["v"] != HOLD_VERSION
        ):
            raise StoreError(f"{self._path} isn't version {HOLD_VERSION}. {FIX}")
        seen = data.get("seen", {})
        if not isinstance(seen, dict) or not all(
            _is_texts(row) for row in [data.get("released", []), *seen.values()]
        ):
            raise StoreError(f"{self._path} has a bad field. {FIX}")
        return data


def _is_texts(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)
