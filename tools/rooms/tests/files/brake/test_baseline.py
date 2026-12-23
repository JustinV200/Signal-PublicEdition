"""What "half" is measured against, and what is kept of it across restarts."""

import json

import pytest
from fakes.brake_room import Room
from fakes.files_room import settle

from signal_rooms import owner_only
from signal_rooms.files import FILE_VERSION, tombstone_fields


def _others_delete(room: Room, names) -> None:
    """Another member deletes `names`; our copies stay, as nothing removes them yet."""
    current = room.sync.manifest(room.content)
    for name in names:
        fields = tombstone_fields(name, [current[name].current.item])
        room.content.post(room.sync.room_id, FILE_VERSION, fields)


def test_a_restart_before_the_hold_keeps_the_baseline(tmp_path):
    room = Room(tmp_path, 40)
    room.delete(room.names[:15])  # under 20: not held yet
    for n in range(40):
        room.write(f"new{n}.txt")
    assert room.tick() == []
    room.restart()
    room.delete(room.names[15:25])
    assert settle(room.sync, room.content) == [] and room.held() == room.names[:25]


@pytest.mark.parametrize("arrive", ["in the same scan", "while settling"])
def test_new_files_do_not_dilute_a_mass_delete(tmp_path, arrive):
    """B4: replacing a folder's contents deleted all the old ones unasked."""
    room = Room(tmp_path, 40)
    room.delete(room.names)
    if arrive == "while settling":
        assert room.tick() == []
    for n in range(41):
        room.write(f"dir/other{n}.txt")
    assert room.deletes(settle(room.sync, room.content)) == []
    assert room.held() == room.names


def test_after_a_yes_the_rest_is_measured_on_its_own(tmp_path):
    """The next deletes came before a scan saw nothing missing, against the old baseline."""
    room = Room(tmp_path, 100)
    room.delete(room.names[:60])
    settle(room.sync, room.content)
    assert room.yes(room.sync.brake.held) == 60
    room.delete(room.names[60:])
    assert room.deletes(settle(room.sync, room.content)) == []
    assert room.held() == room.names[60:]


@pytest.mark.parametrize("restart", [False, True], ids=["running", "restarted"])
def test_files_the_room_already_deleted_do_not_count(tmp_path, restart):
    """Their records stayed, so a wipe of everything the room still had was under "half"."""
    room = Room(tmp_path, 100)
    _others_delete(room, room.names[:60])
    room.tick()
    if restart:
        room.restart()
    room.delete(room.names)
    assert room.deletes(settle(room.sync, room.content)) == []
    assert room.held() == room.names[60:]


def test_others_deleting_during_an_episode_shrink_the_baseline(tmp_path):
    room = Room(tmp_path, 100)
    room.delete(room.names[:15])
    assert room.tick() == []  # the episode begins with 100 files
    _others_delete(room, room.names[40:])
    room.delete(room.names[15:25])
    assert room.deletes(settle(room.sync, room.content)) == []
    assert room.held() == room.names[:25]  # 25 of the 40 the room still has


def test_a_slow_delete_and_then_the_rest_at_once(tmp_path, monkeypatch):
    """The files that had gone out stayed in the baseline, so all the rest went unasked."""
    monkeypatch.setattr(owner_only, "restrict_to_owner", lambda path: None)  # icacls is slow
    room = Room(tmp_path, 130)
    for name in room.names[:80]:
        room.delete([name])
        room.tick(5)
    room.delete(room.names[80:])
    assert room.deletes(settle(room.sync, room.content)) == []
    left = sorted(set(room.names) - set(room.posted()))
    assert len(left) > 60 and room.held() == left


def _rename(room: Room, names) -> None:
    for name in names:
        (room.folder / name).rename(room.folder / name.replace("dir/", "dir/moved-"))


@pytest.mark.parametrize("when", ["before the episode", "during the episode"])
def test_a_renamed_file_counts_once(tmp_path, when):
    room = Room(tmp_path, 100)
    if when == "before the episode":  # counted twice, "half" grew and the 55 went unasked
        _rename(room, room.names[:45])
        assert room.tick() == []
        room.delete(room.names[45:])
        assert room.tick(2) == []
        assert room.deletes(settle(room.sync, room.content)) == room.names[:45]
        assert room.held() == room.names[45:]
    else:  # the new name takes the old one's place, or 22 of 100 would read as half
        room.delete(room.names[60:61])
        _rename(room, room.names[:60])
        assert room.tick() == []
        room.delete(room.names[61:62])
        assert room.tick(8) == []
        assert room.tick(2) == room.names[:60]  # the renames go; the episode goes on
        room.delete(room.names[62:82])
        assert room.deletes(settle(room.sync, room.content)) == room.names[60:82]
        assert room.held() == []


@pytest.mark.parametrize(
    ("saved", "missing", "is_held"),
    [
        ({"held": "junk"}, 25, True),
        ({"held": "junk"}, 19, False),
        ({"baseline": 10**30}, 25, True),  # once read as a number that made "half" unreachable
        ({}, 41, True),  # a record from before the brake: measured against what it has
    ],
    ids=["damaged", "damaged, 19 missing", "huge number", "no fields"],
)
def test_saved_values_that_are_damaged_or_absent(tmp_path, saved, missing, is_held):
    room = Room(tmp_path, 80)
    room.delete(room.names[:missing])
    data = json.loads(room.state.read_text(encoding="utf-8"))
    assert "baseline" not in data and "held" not in data
    room.state.write_text(json.dumps({**data, **saved}), encoding="utf-8")
    room.restart()
    out = room.deletes(settle(room.sync, room.content))
    gone = room.names[:missing]
    assert (out, room.held()) == (([], gone) if is_held else (gone, []))
