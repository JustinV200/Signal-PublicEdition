"""RoomContentApi: the `room_content` component other units post and read items through.

Part of sync/. Implements the `RoomContent` protocol of files/room_sync.py: it owns signing with
our identity key and endpoint, under the room's lock, and tells the engine after each post so
members hear about it at once (the notify of spec 7.8).
"""

import time
from collections.abc import Callable, Mapping
from typing import Any

from signal_rooms.content import TYPE_MIN_MODE, ItemError
from signal_rooms.identity import LoadedIdentity
from signal_rooms.log.rules import mode_allows
from signal_rooms.signing import SignedRecord
from signal_rooms.store import FolderGone
from signal_rooms.sync.rooms import RoomSet


class RoomContentApi:
    """Post and read signed content items of the open rooms."""

    def __init__(
        self,
        rooms: RoomSet,
        identity: LoadedIdentity,
        on_post: Callable[[str], None],
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._rooms = rooms
        self._identity = identity
        self._on_post = on_post
        self._clock = clock

    def can_post(self, room_id: str, item_type: str) -> bool:
        """Whether we may post `item_type` in the room now (member, live room, mode high enough,
        not held after a restore)."""
        room = self._rooms.get(room_id)
        needed = TYPE_MIN_MODE.get(item_type)
        if room is None or needed is None or not room.content_open():
            return False
        if room.index_status != "member":  # still joining: nothing is posted before "joined"
            return False
        # Nothing is written in a direct message before both are in: if both people started one
        # at once, one of the two rooms is dropped, and it must be empty.
        if room.dm and len(room.view.current().members) < 2:
            return False
        return mode_allows(room.own_mode(), needed) and not room.is_held()

    def held_words(self, room_id: str) -> str | None:
        """Why the restore hold keeps us from posting there, for the user; None when it doesn't."""
        room = self._rooms.get(room_id)
        return room.held_words() if room else None

    def post(self, room_id: str, item_type: str, fields: Mapping[str, Any]) -> SignedRecord:
        """Sign and store a new item at the current time, then notify the room's members.

        Raises:
            ItemError: no such room or its folder is gone, the room is held after a restore, or it
                wouldn't accept the item.
            OSError: the item couldn't be written.
        """
        room = self._rooms.get(room_id)
        if room is None:
            raise ItemError("no such room")
        if room.index_status != "member":
            raise ItemError("this room's join isn't complete yet")
        with room.lock:
            if words := room.held_words():  # before signing: a refused item still takes a number
                raise ItemError(words)
            identity = self._identity
            try:
                record = room.items.post(
                    identity.identity_key,
                    room.view,
                    item_type,
                    fields,
                    identity.endpoint_id,
                    int(self._clock()),
                )
            except FolderGone as error:
                raise ItemError(str(error)) from error
        self._on_post(room_id)
        return record

    def accepted(self, room_id: str, item_type: str) -> list[tuple[SignedRecord, dict]]:
        """(record, fields) of the accepted items of `item_type` whose fields we hold."""
        room = self._rooms.get(room_id)
        if room is None:
            return []
        with room.lock:
            store = room.items.store
            pairs = [(r, store.fields(r.hash)) for r in room.items.accepted()]
            return [(r, f) for r, f in pairs if r.body["type"] == item_type and f is not None]
