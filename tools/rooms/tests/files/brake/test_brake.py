"""The delete brake: quiet, hold, what survives a restart, renames and taken names."""

import os

import pytest
from fakes.brake_room import Room
from fakes.files_room import make_dir_link, settle

from signal_rooms.files import walk as walk_module


@pytest.mark.parametrize("meanwhile", ["back", "unlistable"])
def test_a_delete_goes_out_only_after_it_settles(tmp_path, monkeypatch, meanwhile):
    room = Room(tmp_path, 2)
    name = room.names[0]
    room.delete([name])
    assert room.tick() == [] and room.tick(9) == []
    with monkeypatch.context() as patch:
        if meanwhile == "back":
            room.write(name)
        else:
            real = os.scandir

            def scandir(path):
                if str(path).endswith("dir"):
                    raise PermissionError
                return real(path)

            patch.setattr(walk_module.os, "scandir", scandir)
        assert room.tick(5) == []
    if meanwhile == "back":
        room.delete([name])
    assert room.tick(1) == [] and room.tick(9) == []  # the clock started again
    assert room.tick(1) == [name]


@pytest.mark.parametrize(
    ("files", "deleted", "is_held"),
    [(40, 20, True), (38, 19, False), (41, 20, False)],
    ids=["20 and half", "19", "under half"],
)
def test_only_a_mass_delete_is_held(tmp_path, files, deleted, is_held):
    room = Room(tmp_path, files)
    room.delete(room.names[:deleted])
    out = room.deletes(settle(room.sync, room.content))
    assert (out, room.held()) == (([], room.names[:deleted]) if is_held else (out, []))
    assert len(out) == (0 if is_held else deleted)


def test_a_slow_delete_is_not_posted_in_batches(tmp_path):
    """B3: each file once settled on its own, so a minute-long `rm -rf` leaked out."""
    room = Room(tmp_path, 60)
    for name in room.names:
        room.delete([name])
        assert room.tick(1) == []
    assert room.tick(10) == [] and room.held() == room.names


@pytest.mark.parametrize("back", [45, 0], ids=["rebuilt", "gone for good"])
def test_only_what_stays_missing_is_held(tmp_path, back):
    """A scan between a clean rebuild's delete and rewrite once held the leftovers for good."""
    room = Room(tmp_path, 60)
    room.delete(room.names[:50])
    assert room.tick() == []
    for name in room.names[:back]:
        room.write(name)
    assert room.tick(2) == []
    out = room.deletes(settle(room.sync, room.content))
    gone = room.names[back:50]
    assert (out, room.held()) == ((gone, []) if back else ([], gone))


def test_a_few_deletes_go_out_while_others_keep_coming(tmp_path):
    """With under 20 missing, a busy file can't hold back the rest for ever."""
    room = Room(tmp_path, 30)
    out = {}
    for at in range(0, 80, 8):
        room.delete([room.names[at // 8]])
        out[at] = room.tick(8)
    assert [at for at, paths in out.items() if paths] == [64, 72]
    assert out[64] == room.names[:1]


def test_held_survives_a_restart_in_a_grown_folder(tmp_path):
    """B2: the hold was worked out again against a record the new files had grown."""
    room = Room(tmp_path, 40)
    room.delete(room.names[:30])
    settle(room.sync, room.content)
    for n in range(21):
        room.write(f"new{n}.txt")
    room.tick()
    room.restart()
    assert room.tick() == [] and room.held() == room.names[:30]  # held at once
    assert settle(room.sync, room.content) == []
    rows = {row.path: row.note for row in room.sync.rows(room.content)}
    assert rows[room.names[0]] == "deleted here, waiting for your OK" and rows[room.names[30]] == ""
    with room.sync.lock:
        room.sync.brake.pause()  # a scan that couldn't look keeps the hold
    for name in room.names[:25]:  # moved back one by one: the rest must not slip out
        room.write(name)
    assert room.tick(90) == [] and room.tick(90) == [] and room.held() == room.names[25:30]
    assert room.posted() == []


@pytest.mark.parametrize("then", ["kept", "deleted"])
def test_a_renamed_folder_goes_out(tmp_path, then):
    room = Room(tmp_path, 25)
    os.rename(room.folder / "dir", room.folder / "new")
    assert room.tick() == []  # the old names still settle
    if then == "deleted":  # the new names go too: it was a delete after all
        for name in room.names:
            (room.folder / "new" / name.removeprefix("dir/")).unlink()
        assert room.tick(10) == [] and room.tick(10) == []
        assert set(room.names) < set(room.held()) and len(room.held()) == 50
    else:
        assert room.tick(10) == room.names


@pytest.mark.parametrize("shape", ["one file to folder", "folder to file", "onto a hold"])
def test_a_taken_name_is_braked_and_its_new_file_waits(tmp_path, shape):
    """A file made where the folder was once posted every delete at once, held or not."""
    room = Room(tmp_path, 25)
    if shape == "one file to folder":
        room.delete(room.names[:1])
        (room.folder / room.names[0]).mkdir()
        new, gone = f"{room.names[0]}/inner.txt", room.names[:1]
    else:
        room.delete(room.names)
        (room.folder / "dir").rmdir()
        if shape == "onto a hold":
            settle(room.sync, room.content)
            assert room.held() == room.names
        new, gone = "dir", room.names
    room.write(new)
    room.write("other.txt")  # a file that takes nobody's name goes out as usual
    assert [_path(room, r) for r in room.sync.tick(room.content)] == ["other.txt"]
    posted = [_path(room, r) for r in settle(room.sync, room.content)]
    if len(gone) > 1:
        assert posted == [] and room.held() == gone
        assert room.yes(room.sync.brake.held) == 25
        posted = gone + [_path(room, r) for r in room.sync.tick(room.content)]
    assert posted == [*gone, new]  # the delete before the file that has the name


@pytest.mark.parametrize("why", ["a busy file", "a held folder turned into a link"])
def test_a_hold_is_neither_put_off_nor_left_unanswerable(tmp_path, why):
    room = Room(tmp_path, 41)
    if why == "a busy file":  # one file coming and going once kept a mass delete from holding
        room.delete(room.names[:30])
        for _ in range(8):
            room.delete(room.names[30:31])
            room.tick(4)
            room.write(room.names[30])
            room.tick(4)
        assert room.held() == room.names[:30]
    else:  # nothing to answer under the link, so later deletes must not join the hold
        for name in ("a.txt", "b.txt"):
            room.write(name)
        room.tick()
        room.delete(room.names)
        settle(room.sync, room.content)
        os.rename(room.folder / "dir", tmp_path / "moved")
        make_dir_link(tmp_path / "moved", room.folder / "dir")
        room.delete(["a.txt"])
        assert room.deletes(settle(room.sync, room.content)) == ["a.txt"]


def _path(room: Room, record) -> str:
    return room.content.items.store.fields(record.hash)["path"]
