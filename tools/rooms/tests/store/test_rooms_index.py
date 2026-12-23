"""The rooms index round-trips and refuses bad data loudly."""

import json
import os
from pathlib import Path

import pytest

from signal_rooms.store import (
    RoomEntry,
    StoreError,
    add_room,
    get_room,
    load_rooms,
    remove_room,
    update_room,
)

ROOM_ID = "ab" * 32


def _entry(room_id=ROOM_ID, status="pending") -> RoomEntry:
    return RoomEntry(room_id, "Team", "C:/Rooms/Team", status, 1766300000)


def test_add_update_remove_round_trip(tmp_path):
    assert load_rooms(tmp_path) == []
    add_room(tmp_path, _entry())
    assert get_room(tmp_path, ROOM_ID) == _entry()
    assert update_room(tmp_path, ROOM_ID, status="member").status == "member"
    assert load_rooms(tmp_path)[0].status == "member"
    remove_room(tmp_path, ROOM_ID)
    assert load_rooms(tmp_path) == []


def test_add_refuses_duplicate_and_bad_status(tmp_path):
    add_room(tmp_path, _entry())
    with pytest.raises(StoreError):
        add_room(tmp_path, _entry())
    with pytest.raises(StoreError):
        add_room(tmp_path, _entry("cd" * 32, status="boss"))
    with pytest.raises(StoreError):
        update_room(tmp_path, ROOM_ID, colour="red")


@pytest.mark.parametrize(
    "text",
    ["not json", json.dumps({"v": 2, "rooms": []}), json.dumps({"v": 1, "rooms": [{"id": "x"}]})],
)
def test_corrupt_files_raise(tmp_path, text):
    (tmp_path / "rooms.json").write_text(text, encoding="utf-8")
    with pytest.raises(StoreError):
        load_rooms(tmp_path)


def test_version_true_is_not_version_one(tmp_path):
    (tmp_path / "rooms.json").write_text('{"v": true, "rooms": []}', encoding="utf-8")
    with pytest.raises(StoreError):
        load_rooms(tmp_path)


@pytest.mark.skipif(os.name != "nt", reason="only Windows clashes with a file being replaced")
@pytest.mark.parametrize("clash", [PermissionError, FileNotFoundError])
def test_read_waits_out_a_replace_clash(tmp_path, monkeypatch, clash):
    """PermissionError refused /chat/send; "missing" let the next add_room wipe the index."""
    add_room(tmp_path, _entry())
    real_read = Path.read_text
    clashes = [clash("mid-replace")]

    def flaky(path, *args, **kwargs):
        if clashes:
            raise clashes.pop()
        return real_read(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", flaky)
    assert load_rooms(tmp_path) == [_entry()] and not clashes


def test_saving_an_ordinary_room_keeps_the_direct_messages(tmp_path):
    dm = RoomEntry("cd" * 32, "Direct message", "C:/x/dm", "member", 1, dm="ef" * 32)
    add_room(tmp_path, dm)
    add_room(tmp_path, _entry())  # a row without the new fields, as an old file holds
    update_room(tmp_path, ROOM_ID, status="member")
    assert [r.room_id for r in load_rooms(tmp_path)] == [ROOM_ID]
    assert dm in load_rooms(tmp_path, dms=True) and get_room(tmp_path, dm.room_id) == dm
    remove_room(tmp_path, ROOM_ID)
    assert load_rooms(tmp_path, dms=True) == [dm]
