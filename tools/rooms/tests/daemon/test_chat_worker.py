"""The chat worker renders member rooms only, and idles until `room_content` exists."""

from types import SimpleNamespace

import pytest
from fakes.content_room import ContentRoom, pub
from fakes.files_room import FakeRoomContent

from signal_rooms.content import ContentStore, RoomItems
from signal_rooms.daemon.api.routes.chat import ROUTES
from signal_rooms.daemon.service import ServiceError
from signal_rooms.daemon.workers.chat import make
from signal_rooms.store import RoomEntry, add_room
from signal_rooms.sync.rooms import FOLDER_MISSING, RoomSet


def test_worker_renders_member_rooms_only(tmp_path):
    state = tmp_path / "state"
    room = ContentRoom()
    identity = SimpleNamespace(identity_public_key=pub(room.owner))
    context = SimpleNamespace(state_dir=state, components={}, identity=identity)
    context.add_component = lambda name, value: context.components.update({name: value})
    worker = make(context)
    assert context.components["chat"] is not None
    worker.tick_all()  # no room_content and no rooms: nothing happens

    folders = {}
    for room_id, status in ((room.room, "member"), ("ab" * 32, "removed")):
        folders[status] = tmp_path / status
        folders[status].mkdir()
        add_room(state, RoomEntry(room_id, "R", str(folders[status]), status, 1))
    items = RoomItems(ContentStore(tmp_path / "items", room.room))
    context.components["room_content"] = FakeRoomContent(room, items, room.owner)
    context.components["sync"] = _sync(lambda _: room.open_room())
    context.components["chat"].send(room.room, "hello")
    worker.tick_all()
    assert "> hello" in (folders["member"] / "chat.md").read_text(encoding="utf-8")
    assert not (folders["removed"] / "chat.md").exists()


def _sync(get):
    rooms = SimpleNamespace(get=get, folder_missing=lambda _: None)
    return SimpleNamespace(rooms=rooms)


def test_a_room_that_is_not_open_keeps_its_chat_file(tmp_path):
    state, folder, room = tmp_path / "state", tmp_path / "folder", ContentRoom()
    folder.mkdir()
    add_room(state, RoomEntry(room.room, "R", str(folder), "member", 1))
    items = RoomItems(ContentStore(tmp_path / "items", room.room))
    components = {
        "room_content": FakeRoomContent(room, items, room.owner),
        "sync": _sync(lambda _: room.open_room()),
    }
    identity = SimpleNamespace(identity_public_key=pub(room.owner))
    context = SimpleNamespace(state_dir=state, components=components, identity=identity)
    context.add_component = lambda name, value: components.update({name: value})
    context.component = components.__getitem__
    worker = make(context)
    components["chat"].send(room.room, "hello")
    worker.tick_all()
    before = (folder / "chat.md").read_bytes()
    assert b"> hello" in before

    components["sync"] = _sync(lambda _: None)
    components["room_content"].accepted = lambda room_id, kind: []  # as the real one does
    make(context).tick_all()  # a new worker over the same state: the daemon restarted
    assert (folder / "chat.md").read_bytes() == before
    (listing,) = (route for route in ROUTES if route.path == "/chat/list")
    with pytest.raises(ServiceError, match="isn't ready yet"):
        listing.handler(context, {"room": room.room})

    # A real RoomSet: first the log hasn't arrived (opens empty), then no folder (not opened).
    for folder_there in (True, False):
        if not folder_there:
            folder.rename(tmp_path / "moved")
        rooms = RoomSet(state, pub(room.owner))
        rooms.reload()
        assert (rooms.get(room.room) is not None) is folder_there
        components["sync"] = SimpleNamespace(rooms=rooms)
        make(context).tick_all()
        kept = folder if folder_there else tmp_path / "moved"
        assert (kept / "chat.md").read_bytes() == before
        words = "isn't ready yet" if folder_there else FOLDER_MISSING
        with pytest.raises(ServiceError, match=words):
            listing.handler(context, {"room": room.room})
