"""The files worker scans member rooms only, and idles until `room_content` exists."""

from types import SimpleNamespace

from fakes.content_room import ContentRoom
from fakes.files_room import FakeRoomContent

from signal_rooms.content import ContentStore, RoomItems
from signal_rooms.daemon.workers import files as files_worker
from signal_rooms.daemon.workers.files import make
from signal_rooms.store import RoomEntry, add_room


def test_worker_ticks_member_rooms_only(tmp_path, monkeypatch):
    state = tmp_path / "state"
    context = SimpleNamespace(state_dir=state, components={})
    context.add_component = lambda name, value: context.components.update({name: value})
    worker = make(context)
    assert context.components["files"] is worker
    worker.tick_all()  # no room_content and no rooms: nothing happens

    room = ContentRoom()
    other = "ab" * 32
    for room_id, status in ((room.room, "member"), (other, "removed")):
        folder = tmp_path / status
        folder.mkdir()
        (folder / "a.txt").write_bytes(b"x")
        add_room(state, RoomEntry(room_id, "R", str(folder), status, 1))
    items = RoomItems(ContentStore(tmp_path / "items", room.room))
    content = FakeRoomContent(room, items, room.owner)
    context.components["room_content"] = content
    worker.tick_all()  # no sync engine to name our membership: nothing is scanned
    assert content.accepted(room.room, "file_version") == []
    context.components["sync"] = object()
    monkeypatch.setattr(files_worker, "admission_of", lambda engine, room_id: "us")
    worker.tick_all()
    assert len(content.accepted(room.room, "file_version")) == 1
