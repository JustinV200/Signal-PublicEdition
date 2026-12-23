"""A fake `room_content` for the files scanner: real RoomItems over a ContentRoom, owner posts."""

import os
import sys
import threading
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.content_room import ContentRoom, pub
from fakes.rules_script import NODE

from signal_rooms.content import ContentStore, RoomItems
from signal_rooms.files import FileSync, SyncState
from signal_rooms.files.brake import SETTLE_S
from signal_rooms.log.rules import MODE_LEVELS, effective_mode, is_member


class FakeRoomContent:
    """Implements `RoomContent` for one room; `ts` counts up from 2000 per post."""

    def __init__(self, room: ContentRoom, items: RoomItems, key: Ed25519PrivateKey) -> None:
        self.room, self.items, self.key = room, items, key
        self._ts = 2000

    def can_post(self, room_id: str, item_type: str) -> bool:
        """Full trust or better for our key."""
        state = self.room.view().current()
        me = pub(self.key)
        return (
            is_member(state, me)
            and MODE_LEVELS[effective_mode(state, me)] >= MODE_LEVELS["full_trust"]
        )

    def held_words(self, room_id: str) -> str | None:
        """Never held after a restore."""
        return None

    def post(self, room_id: str, item_type: str, fields):
        """Sign and store an item at a counting time."""
        self._ts += 1
        return self.items.post(self.key, self.room.view(), item_type, fields, NODE, self._ts)

    def accepted(self, room_id: str, item_type: str):
        """(record, fields) of accepted items of `item_type`."""
        return [
            (r, self.items.store.fields(r.hash))
            for r in self.items.accepted()
            if r.body["type"] == item_type
        ]


class FakeClock:
    """A monotonic clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def settle(sync: FileSync, content: FakeRoomContent) -> list:
    """Tick, let the delete brake's quiet time pass, then tick twice: the second posts the
    deletes, the third any new file that waited for them. Returns everything posted. `sync` must
    have been given a FakeClock."""
    posted = sync.tick(content)
    sync.brake.clock.now += SETTLE_S
    return posted + sync.tick(content) + sync.tick(content)


def make_sync(tmp_path: Path, mode: str = "full_trust"):
    """(FileSync, FakeRoomContent, room folder) for a fresh room owned by our key."""
    room = ContentRoom(mode)
    items = RoomItems(ContentStore(tmp_path / "items", room.room))
    content = FakeRoomContent(room, items, room.owner)
    folder = tmp_path / "folder"
    folder.mkdir()
    state = SyncState(tmp_path / "files.json")
    sync = FileSync(room.room, folder, state, admission=lambda: "us", monotonic=FakeClock())
    return sync, content, folder


def sync_engine(content: FakeRoomContent):
    """What `admission_of` reads of a SyncEngine, replayed from the room's log on each call."""

    def get(room_id: str):
        records = {record.hash: record for record in content.room.log.verified()}
        log = SimpleNamespace(get=records.get, hashes=lambda: list(records))
        view, own = content.room.view(), pub(content.key)
        return SimpleNamespace(lock=threading.Lock(), view=view, own_key=own, log=log)

    return SimpleNamespace(rooms=SimpleNamespace(get=get))


def make_dir_link(target, link):
    """Make a directory link (junction on Windows), or skip the test."""
    try:
        if sys.platform == "win32":
            import _winapi

            _winapi.CreateJunction(str(target), str(link))
        else:
            os.symlink(target, link, target_is_directory=True)
    except OSError:
        pytest.skip("can't make a directory link here")
