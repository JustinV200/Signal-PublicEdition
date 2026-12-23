"""Ordinary use erases no content: what a change hides comes back when it is undone."""

import pytest
from fakes.content_room import ContentRoom
from fakes.rules_script import defaults

from signal_rooms.content import ContentStore, RoomItems


def _items(tmp_path, room):
    return RoomItems(ContentStore(tmp_path / "items", room.room))


@pytest.mark.parametrize("undone", ["mode", "kick"])
def test_content_hidden_by_a_change_comes_back_when_it_is_undone(tmp_path, undone):
    room = ContentRoom()
    room.join(room.a)
    version = room.item(room.a, 1, None, "file_version", path="x")
    receiver, before = _items(tmp_path, room), room.view()
    receiver.receive(room.bundle(version), before)
    if undone == "mode":
        room.set_mode("secure")
    else:
        room.kick(room.a, None, None)
    receiver.recheck(room.view())
    assert receiver.accepted() == []
    assert receiver.served(room.bundle(version), version.hash) == {"record": version.to_json()}
    if undone == "mode":
        room.set_mode("full_trust")
        room.opt_in(room.a, "full_trust")
    after = room.view() if undone == "mode" else before  # the kick lost to a crossed entry
    receiver.recheck(after)
    assert receiver.accepted() == [version] and receiver.missing_fields() == []


def test_first_items_survive_reordered_votes(tmp_path):
    """Two approvals cross. The one the joiner's first item sits on is ordered first, where it
    doesn't finish the admission; the item still counts, by the state right after it."""
    room = ContentRoom()
    room.join(room.a)
    request = room._add(room.b, "join_request", via=room.code, **defaults("join_request", 1))  # noqa: SLF001
    mine = room._add(room.a, "approve", request=request)  # noqa: SLF001
    room.head = request
    room._add(room.owner, "approve", request=request)  # noqa: SLF001
    crossed = room.head
    receiver, view = _items(tmp_path, room), room.view()
    for head in (mine, crossed):
        item = room.item(room.b, 1, None, head=head)
        got = receiver.receive(room.bundle(item), view)
        assert not got.verdict.unfit, got.verdict
        receiver._store.remove(item.hash)  # noqa: SLF001
        receiver.recheck(view)
