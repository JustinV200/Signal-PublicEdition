"""A live room for the feed tests: real log, items, content API and chat, on a temp state dir.

`me` owns the room and `other` is a member (swapped with `owned=False`); `third` is nobody
until it asks to join. The clock is fixed just after the log's first entries, so nothing is
history unless a test says so.
"""

from types import SimpleNamespace

import pytest
from fakes.sync_room import RoomLog, new_signer, register

from signal_rooms.chat import RoomChat, chat_fields
from signal_rooms.events import Collector, EventFeed, lookup_names
from signal_rooms.events.store import EventStore, open_database
from signal_rooms.files import version_fields
from signal_rooms.sync.content_api import RoomContentApi
from signal_rooms.sync.rooms import RoomSet


class EventRoom:
    """One room as install `me` sees it, with a feed and collector over it."""

    def __init__(self, tmp_path, owned: bool = True) -> None:
        self.me, self.other, self.third = new_signer(1), new_signer(2), new_signer(3)
        owner, member = (self.me, self.other) if owned else (self.other, self.me)
        self.log = RoomLog(owner)
        self.log.join(member, [owner])
        self.now = self.log.now + 100
        self.state = tmp_path / "state"
        register(self.state, tmp_path / "rooms", self.log, self.log.records())
        self._known = len(self.log.entries)
        rooms = RoomSet(self.state, self.me.pub)
        rooms.reload()
        self.room = rooms.get(self.log.room)
        identity = SimpleNamespace(
            identity_key=self.me.key, identity_public_key=self.me.pub, endpoint_id=self.me.node
        )
        content = RoomContentApi(rooms, identity, lambda _: None, lambda: self.now)
        self.warnings: dict = {}
        components = {
            "sync": SimpleNamespace(rooms=rooms),
            "room_content": content,
            "chat": RoomChat(lambda: content, self.state, self.me.pub, rooms.get),
            "wip": SimpleNamespace(warnings=lambda: self.warnings),
        }
        self.context = SimpleNamespace(
            state_dir=self.state, identity=identity, components=components
        )
        self.context.component = components.__getitem__
        self.open_feed()

    def open_feed(self) -> None:
        """(Re)open the database, feed and collector, as a restart does."""
        self.store = EventStore(open_database(self.state / "events.db"))
        self.feed = EventFeed(
            self.store, lambda _: lookup_names(self.room), self.me.pub, lambda: self.now
        )
        self.context.components["events"] = self.feed
        self.collector = Collector(self.context, self.feed, self.store, lambda: self.now)

    def sync_log(self) -> None:
        """Give the room the log entries added since the last call."""
        for record in self.log.records()[self._known :]:
            self.room.append(record)
        self._known = len(self.log.entries)

    def post(self, by, item_type: str, fields: dict, ts: int | None = None):
        """An item signed by `by`, as if it had synced here."""
        items = self.room.items
        return items.post(by.key, self.room.view, item_type, fields, by.node, ts or self.now)

    def say(self, by, text: str, ts: int | None = None):
        return self.post(by, "chat", chat_fields(text), ts)

    def share(self, by, path: str, ts: int | None = None):
        return self.post(
            by, "file_version", version_fields(path, ("ab" * 32, 3, False), [], "x"), ts
        )

    def collect(self) -> bool:
        return self.collector.collect_room(self.room)

    def events(self, *kinds: str) -> list[dict]:
        return self.feed.page(None, 200, None, kinds)["events"]


@pytest.fixture
def event_room(tmp_path, request):
    room = EventRoom(tmp_path, getattr(request, "param", True))
    yield room
    room.store.close()
