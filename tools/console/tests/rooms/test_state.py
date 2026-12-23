"""The saved UI values, the room leases and the shared read."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from signal_console.rooms import RoomsError, RoomsUi, RoomsUiState, room_index
from signal_console.rooms.errors import not_built
from signal_console.rooms.hold import Hold
from signal_console.rooms.leases import RoomLeases

ROOM = "a" * 64


async def test_update_keeps_the_other_values_and_odd_ones_read_as_unset(tmp_path):
    path = tmp_path / "rooms-ui.json"
    state = RoomsUiState(path)
    await state.update(last_room=ROOM, email="a@b.c")
    assert await state.update(email=None) == RoomsUi(last_room=ROOM)

    path.write_text(json.dumps({"v": 1, "lastRoom": "nope", "email": 5, "other": 1}))
    assert await state.read() == RoomsUi()
    await state.update(email="x@y.z")
    assert json.loads(path.read_text())["other"] == 1
    path.write_text("[not json")
    assert await state.read() == RoomsUi()


def _busy(real, times):
    """`real`, failing as Windows does on a file another thread has open, `times` times."""
    left = [times]

    def call(*args):
        if left[0] > 0:
            left[0] -= 1
            raise PermissionError("in use")
        return real(*args)

    return call


async def test_a_busy_file_is_retried_and_an_unreadable_one_never_reads_as_unset(
    tmp_path, monkeypatch, caplog
):
    state = RoomsUiState(tmp_path / "rooms-ui.json")
    await state.update(email="a@b.c")
    monkeypatch.setattr(os, "replace", _busy(os.replace, 2))
    monkeypatch.setattr(Path, "read_bytes", _busy(Path.read_bytes, 2))
    assert (await state.update(last_room=ROOM)).email == "a@b.c"
    assert (await state.read()).last_room == ROOM

    monkeypatch.setattr(Path, "read_bytes", _busy(Path.read_bytes, 1000))
    for _ in range(2):
        with pytest.raises(OSError):
            await state.read()
    assert caplog.text.count("can't read rooms-ui.json") == 1


async def test_a_bad_rooms_list_is_logged_once_per_change(tmp_path, caplog):
    class NoListRoute:  # a daemon without /rooms/list, so rooms.json is read
        folder = tmp_path

        async def read(self, path, **_):
            raise not_built()

    path = tmp_path / "rooms.json"
    for text, raises in [("x", True), ("x", True), ('{"v":1,"rooms":[]}', False), ("x", True)]:
        path.write_text(text)
        if raises:
            with pytest.raises(RoomsError):
                await room_index(NoListRoute())
        else:
            assert (await room_index(NoListRoute())).entries == ()
    assert caplog.text.count("rooms list from rooms.json") == 2

    path.write_text('{"v":1,"rooms":[{}, 7]}')
    for _ in range(2):
        assert (await room_index(NoListRoute())).entries == ()
    assert caplog.text.count("skipped 2 bad rows") == 1


async def test_direct_messages_are_not_rooms_nor_bad_rows(tmp_path):
    class NoListRoute:
        folder = tmp_path

        async def read(self, path, **_):
            raise not_built()

    room = {"id": ROOM, "name": "Website project", "folder": None, "status": "member"}
    direct = {**room, "id": "b" * 64, "dm": "c" * 64}
    null = {**room, "id": "d" * 64, "dm": None}
    (tmp_path / "rooms.json").write_text(json.dumps({"v": 1, "rooms": [room, direct, null]}))
    index = await room_index(NoListRoute())
    assert [entry.id for entry in index.entries] == [ROOM, "d" * 64]
    assert index.is_whole


def test_leases_expire_and_stay_at_eight():
    now = [0.0]
    leases = RoomLeases(lambda: now[0])
    for name in "abcdefgh":
        leases.renew(name)
    leases.renew("a")  # now the newest, so "b" is the one a ninth ends
    leases.renew("i")
    assert leases.active() == tuple("cdefghai")
    now[0] = 44.9
    leases.renew("c")
    now[0] = 45.0
    assert leases.active() == ("c",)


async def test_a_read_overtaken_by_a_drop_is_not_kept():
    hold = Hold(100.0, lambda: 0.0)
    gate, results = asyncio.Event(), iter(["old", "new"])

    async def read():
        await gate.wait()
        return next(results)

    first = asyncio.create_task(hold.get(read))
    await asyncio.sleep(0)  # the read is now running
    hold.drop()
    gate.set()
    assert await first == "old"
    assert await hold.get(read) == "new"
    assert await hold.get(read) == "new"  # held
