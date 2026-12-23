"""A room with real signed items and a RoomChat over it, shared by the chat tests."""

import time
from types import SimpleNamespace

import pytest
from fakes.content_room import ContentRoom, pub
from fakes.files_room import FakeRoomContent

from signal_rooms.chat import RoomChat
from signal_rooms.content import ContentStore, RoomItems
from signal_rooms.store import RoomEntry, add_room


@pytest.fixture
def chat_env(tmp_path):
    """Owner-run room (`room`, `content`, `chat`, `entry`, `folder`, `items`) in a member folder.

    `clock.back` sets the PC's clock that many seconds back for the thread order."""
    room = ContentRoom("full_trust")
    state, folder = tmp_path / "state", tmp_path / "folder"
    folder.mkdir()
    entry = RoomEntry(room.room, "Team", str(folder), "member", 1)
    add_room(state, entry)
    items = RoomItems(ContentStore(tmp_path / "items", room.room))
    content = FakeRoomContent(room, items, room.owner)
    clock = SimpleNamespace(back=0)
    chat = RoomChat(
        lambda: content,
        state,
        pub(room.owner),
        lambda _: room.open_room(),
        lambda: time.time() - clock.back,
    )
    return SimpleNamespace(
        room=room,
        content=content,
        chat=chat,
        entry=entry,
        folder=folder,
        items=items,
        clock=clock,
    )
