"""A waiting share and the owner's answer: a yes sends the frozen bytes or nothing."""

import base64
import hashlib
import json
from dataclasses import replace

import pytest

from signal_rooms.code.share import ShareError
from signal_rooms.code.share import store as store_module
from signal_rooms.store import update_room_settings

from .conftest import put_file, room_files


@pytest.fixture
def waiting(world):
    """`app.py` waiting for a yes: (share id, the sha256 shown, the frozen bytes)."""
    world.service.setting(world.room, "ask")
    data = (world.clone.path / "app.py").read_bytes()
    reply = world.share(world.clone.path / "app.py")
    assert reply["state"] == "waiting" and room_files(world) == {}
    (entry,) = world.service.pending(world.room)["pending"]
    assert (entry["id"], entry["source"], entry["why"]) == (reply["id"], "app.py", "setting")
    shown = world.service.content(world.room, reply["id"], 0, 524288)
    assert base64.b64decode(shown["data"]) == data
    assert shown["sha256"] == hashlib.sha256(data).hexdigest()
    assert [(f.kind, f.data["id"]) for f in world.events.added] == [("share_waiting", reply["id"])]
    return reply["id"], shown["sha256"], data


def _folder(world, share_id):
    return world.state_dir / "rooms" / world.room / "shares" / share_id


def _nothing(world, share_id):
    pass


def _source_edited(world, share_id):
    (world.clone.path / "app.py").write_text("changed after the question\n")


def _source_deleted(world, share_id):
    (world.clone.path / "app.py").unlink()


@pytest.mark.parametrize("change", [_nothing, _source_edited, _source_deleted])
def test_yes_shares_the_frozen_bytes(world, waiting, change):
    share_id, sha256, data = waiting
    change(world, share_id)
    reply = world.service.answer(world.room, share_id, True, sha256)
    assert reply["state"] == "shared" and room_files(world) == {reply["path"]: data}
    assert world.service.pending(world.room) == {"pending": []}


def _data_replaced(world, share_id):
    (_folder(world, share_id) / "data").write_bytes(b"other bytes")


def _data_and_meta_replaced(world, share_id):
    other = b"other bytes"
    _data_replaced(world, share_id)
    path = _folder(world, share_id) / "meta.json"
    meta = json.loads(path.read_text())
    meta |= {"sha256": hashlib.sha256(other).hexdigest(), "size": len(other)}
    path.write_text(json.dumps(meta))


def _setting_off(world, share_id):
    update_room_settings(world.state_dir, world.room, lambda s: replace(s, file_sharing="off"))


def _excluded(world, share_id):
    world.rules(exclude=["app.py"])


def _lower_mode(world, share_id):
    world.content_room.set_mode("chat_only")


@pytest.mark.parametrize(
    "change, sha",
    [
        (_nothing, "0" * 64),
        (_nothing, None),
        (_data_replaced, "shown"),
        (_data_and_meta_replaced, "shown"),
        (_setting_off, "shown"),
        (_excluded, "shown"),
        (_lower_mode, "shown"),
    ],
)
def test_yes_refused_keeps_the_entry(world, waiting, change, sha):
    share_id, shown, _ = waiting
    change(world, share_id)
    with pytest.raises(ShareError):
        world.service.answer(world.room, share_id, True, shown if sha == "shown" else sha)
    assert room_files(world) == {}
    assert [e["id"] for e in world.service.pending(world.room)["pending"]] == [share_id]


def test_a_passing_read_error_keeps_the_waiting_share(world, waiting, monkeypatch):
    def locked(path):
        raise PermissionError("held by a scanner")

    with monkeypatch.context() as patch:
        patch.setattr(store_module, "read_text", locked)
        assert world.service.pending(world.room) == {"pending": []}
    assert [e["id"] for e in world.service.pending(world.room)["pending"]] == [waiting[0]]


def test_a_name_that_could_not_be_read_back_is_refused(world):
    world.service.setting(world.room, "ask")
    with pytest.raises(ShareError, match="name"):
        world.share(put_file(world, "odd.txt\u00a0"))
    assert world.service.pending(world.room) == {"pending": []}


def test_no_drops_it(world, waiting):
    share_id = waiting[0]
    assert world.service.answer(world.room, share_id, False, None) == {"state": "refused"}
    assert not _folder(world, share_id).exists() and room_files(world) == {}
    with pytest.raises(ShareError):
        world.service.answer(world.room, share_id, True, waiting[1])
