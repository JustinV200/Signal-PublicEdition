"""ItemStore: the items in `.state/items.json`, changed only under a file lock.

Every change reads the file, applies itself and writes the whole file back atomically while
holding `items.json.lock`, so a second writer waits instead of losing the first's change.
The file is {"items": [item, ...]}; see items/model.py for an item's fields.
"""

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from signal_scheduler.checks import Errors
from signal_scheduler.items import EDITABLE_FIELDS, new_item_id
from signal_scheduler.store.atomic import write_atomic
from signal_scheduler.store.lock import DEFAULT_WAIT_S, file_lock

ITEMS_FILE_NAME = "items.json"


class StoreError(RuntimeError):
    """The items file can't be read as items; the message says why in words."""


class UnknownItemError(LookupError):
    """No item has the given id."""


class InvalidItemError(ValueError):
    """An edit made the item invalid; `errors` holds the field errors."""

    def __init__(self, errors: Errors) -> None:
        super().__init__("the item isn't valid")
        self.errors = errors


class ItemStore:
    """The item store in one state folder."""

    def __init__(self, state_dir: Path, lock_wait_s: float = DEFAULT_WAIT_S) -> None:
        self.items_file = state_dir / ITEMS_FILE_NAME
        self.lock_file = state_dir / f"{ITEMS_FILE_NAME}.lock"
        self.lock_wait_s = lock_wait_s

    def load(self) -> list[dict]:
        """Every item, oldest first; none if there's no file yet.

        Raises:
            StoreError: The file isn't valid JSON of the right shape (left as is, never
                overwritten, so nothing is lost).
        """
        try:
            data = json.loads(self.items_file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return []
        except ValueError as error:
            raise StoreError(f"{self.items_file} isn't valid JSON: {error}") from error
        if not isinstance(data, dict) or not isinstance(data.get("items"), list):
            raise StoreError(f"{self.items_file} has no items list")
        return data["items"]

    def get(self, item_id: str) -> dict:
        """The item with `item_id`.

        Raises:
            UnknownItemError: No such item.
        """
        return _find(self.load(), item_id)

    def add(self, fields: dict, creator: str, now: datetime) -> dict:
        """Store a new item from already-validated `fields`, unpaused, made by `creator`."""
        stamp = now.isoformat()
        item = {
            "id": new_item_id(),
            **{key: fields[key] for key in EDITABLE_FIELDS if key in fields},
            "created_by": creator,
            "paused": False,
            "created_at": stamp,
            "updated_at": stamp,
        }
        self._change(lambda items: [*items, item])
        return item

    def edit(
        self, item_id: str, fields: dict, now: datetime, review: Callable[[dict], dict]
    ) -> dict:
        """Merge `fields` over the item's editable fields, review the result, and store it.

        The review runs under the lock, so it always sees the item as stored.

        Args:
            review: Takes the merged editable fields and returns them ready to save, or
                raises InvalidItemError.

        Raises:
            UnknownItemError: No such item.
            InvalidItemError: From `review` (nothing is written).
        """

        def change(items: list[dict]) -> list[dict]:
            current = _find(items, item_id)
            editable = {key: current[key] for key in EDITABLE_FIELDS if key in current}
            # A field sent as null is removed (an edit that drops the conditions).
            combined = {
                key: value for key, value in {**editable, **fields}.items() if value is not None
            }
            merged = review(combined)
            kept = {key: value for key, value in current.items() if key not in EDITABLE_FIELDS}
            updated = {**kept, **merged, "updated_at": now.isoformat()}
            return [updated if item["id"] == item_id else item for item in items]

        return _find(self._change(change), item_id)

    def set_paused(self, item_id: str, is_paused: bool, now: datetime) -> dict:
        """Pause or resume an item. Raises UnknownItemError if there's no such item."""

        def change(items: list[dict]) -> list[dict]:
            _find(items, item_id)
            return [
                {**item, "paused": is_paused, "updated_at": now.isoformat()}
                if item["id"] == item_id
                else item
                for item in items
            ]

        return _find(self._change(change), item_id)

    def delete(self, item_id: str) -> dict:
        """Remove an item and return it. Raises UnknownItemError if there's no such item."""
        removed: list[dict] = []

        def change(items: list[dict]) -> list[dict]:
            removed.append(_find(items, item_id))
            return [item for item in items if item["id"] != item_id]

        self._change(change)
        return removed[0]

    def _change(self, change: Callable[[list[dict]], list[dict]]) -> list[dict]:
        with file_lock(self.lock_file, self.lock_wait_s):
            items = change(self.load())
            write_atomic(self.items_file, json.dumps({"items": items}, indent=2))
        return items


def _find(items: list[dict], item_id: str) -> dict:
    for item in items:
        if item.get("id") == item_id:
            return item
    raise UnknownItemError(f"No item has the id {item_id}.")
