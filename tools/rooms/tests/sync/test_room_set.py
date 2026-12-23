"""A room whose folder is missing stays closed until the daemon restarts."""

import shutil

import pytest
from fakes.content_room import ContentRoom, pub

from signal_rooms.store import RoomEntry, add_room
from signal_rooms.sync.rooms import FOLDER_MISSING, RoomSet


def _files(folder) -> dict:
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


@pytest.mark.parametrize("copied", ["whole", "in part"])
def test_a_folder_put_back_opens_only_at_the_next_start(tmp_path, copied):
    room, folder, state = ContentRoom(), tmp_path / "folder", tmp_path / "state"
    backup = tmp_path / "backup"
    (backup / "log" / "items").mkdir(parents=True)
    (backup / "log" / "note").write_bytes(b"x")
    add_room(state, RoomEntry(room.room, "R", str(folder), "member", 1))
    rooms = RoomSet(state, pub(room.owner))
    rooms.reload()
    assert rooms.get(room.room) is None and not folder.exists()

    if copied == "whole":
        shutil.copytree(backup, folder)
    else:
        (folder / "log").mkdir(parents=True)
    before = _files(folder)
    assert not rooms.reload()
    assert rooms.get(room.room) is None
    assert rooms.folder_missing(room.room) == FOLDER_MISSING
    assert _files(folder) == before

    restarted = RoomSet(state, pub(room.owner))
    restarted.reload()
    assert restarted.get(room.room) is not None
    assert restarted.folder_missing(room.room) is None
