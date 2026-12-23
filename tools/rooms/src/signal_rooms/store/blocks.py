"""The people we blocked: `<state_dir>/blocked.json`, owner only, identity keys and nothing else.

Part of store/. A block stops their direct message cards and their invite cards; it is never sent
to anyone, and shared rooms don't change.
"""

import json
import logging
import threading
from pathlib import Path

from signal_rooms.checks import is_hex
from signal_rooms.owner_only import read_text, write_json_atomic
from signal_rooms.store.errors import StoreError

log = logging.getLogger(__name__)

FILE_NAME = "blocked.json"
VERSION = 1
_lock = threading.Lock()


def blocked_keys(state_dir: Path) -> set[str]:
    """Every blocked key; empty when there is no file.

    Raises:
        StoreError: the file is unreadable or damaged. Callers count that as blocked.
    """
    try:
        data = json.loads(read_text(state_dir / FILE_NAME))
    except FileNotFoundError:
        return set()
    except (OSError, ValueError) as error:
        raise StoreError(f"can't read {FILE_NAME}: {error}") from error
    keys = data.get("keys") if isinstance(data, dict) and data.get("v") == VERSION else None
    if not isinstance(keys, list) or not all(is_hex(key) for key in keys):
        raise StoreError(f"{FILE_NAME} is damaged")
    return set(keys)


def is_blocked(state_dir: Path, key: str) -> bool:
    """Whether `key` is blocked.

    Raises:
        StoreError: as `blocked_keys`.
    """
    return key in blocked_keys(state_dir)


def counts_as_blocked(state_dir: Path, key: str) -> bool:
    """`is_blocked`, with a list that can't be read counting as blocked (and logged)."""
    try:
        return is_blocked(state_dir, key)
    except StoreError as error:
        log.warning("blocks: treating a person as blocked: %s", error)
        return True


def set_blocked(state_dir: Path, key: str, on: bool) -> None:
    """Block or unblock `key`.

    Raises:
        StoreError: a bad key, or the file is damaged.
        OSError: it couldn't be written.
    """
    if not is_hex(key):
        raise StoreError("that isn't a person's key")
    with _lock:
        keys = blocked_keys(state_dir)
        keys = keys | {key} if on else keys - {key}
        write_json_atomic(state_dir / FILE_NAME, {"v": VERSION, "keys": sorted(keys)})
