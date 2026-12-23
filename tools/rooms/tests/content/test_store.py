"""Tests for the content store: files on disk and the answers sync asks for."""

from fakes.content_room import ContentRoom

from signal_rooms.content import ContentStore


def _room_with_items(room):
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    a3 = room.item(room.a, 3, a2.hash)
    b1 = room.item(room.b, 1, None)
    return a1, a2, a3, b1


def test_round_trip_and_reload(tmp_path):
    room = ContentRoom()
    items = _room_with_items(room)
    store = ContentStore(tmp_path / "items", room.room)
    assert [store.add(room.bundle(i)) for i in items] == ["added"] * 4
    assert store.add(room.bundle(items[0])) == "duplicate"
    reloaded = ContentStore(tmp_path / "items", room.room)
    assert reloaded.load() == []
    assert reloaded.heads() == store.heads() and len(store.heads()) == 2


def test_after_is_ascending_limited_and_per_author(tmp_path):
    room = ContentRoom()
    a1, a2, a3, b1 = _room_with_items(room)
    store = ContentStore(tmp_path / "items", room.room)
    for item in (a3, b1, a1, a2):
        store.add(room.bundle(item))
    got = [b["record"] for b in store.after(a1.author, 0, 10)]
    assert got == [i.to_json() for i in (a1, a2, a3)]
    assert [b["record"] for b in store.after(a1.author, 1, 1)] == [a2.to_json()]


def test_a_stub_is_stored_and_served_without_fields(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    store = ContentStore(tmp_path / "items", room.room)
    store.add(room.bundle(a1, stub=True))
    assert store.after(a1.author, 0, 10) == [{"record": a1.to_json()}]
    assert store.fields(a1.hash) is None


def test_a_near_cap_non_ascii_item_survives_a_reload(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    big = room.item(room.a, 1, None, text=chr(0x1F600) * 15_000)  # ~60 KB canonical
    store = ContentStore(tmp_path / "items", room.room)
    store.add(room.bundle(big))
    reloaded = ContentStore(tmp_path / "items", room.room)
    assert reloaded.load() == [] and reloaded.get(big.hash) is not None
