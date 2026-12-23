"""A person's yes to the held deletes: exactly the list shown, in short turns."""

from pathlib import PurePosixPath

import pytest
from fakes.brake_room import Room
from fakes.files_room import settle

from signal_rooms.content import ItemError
from signal_rooms.files import FILE_VERSION, version_fields
from signal_rooms.files.brake import HeldError, send_held
from signal_rooms.files.brake import answer as answer_module


def _held(tmp_path, files: int, deleted: int) -> Room:
    """A room with `files` files, the first `deleted` of them held."""
    room = Room(tmp_path, files)
    room.delete(room.names[:deleted])
    settle(room.sync, room.content)
    return room


@pytest.mark.parametrize("change", ["swapped", "count"])
def test_a_yes_for_another_list_posts_nothing(tmp_path, change):
    room = _held(tmp_path, 40, 30)
    shown = room.sync.brake.held
    count = len(shown.items)
    if change == "swapped":  # same count, other files
        room.write(room.names[0])
        room.delete([room.names[30]])
        settle(room.sync, room.content)
        assert len(room.held()) == count
    else:
        count -= 1
    with pytest.raises(HeldError, match="look again"):
        send_held(room.sync, room.content, count, shown.digest)
    assert room.posted() == []


@pytest.mark.parametrize("change", ["newer version", "returned", "returned in another case"])
def test_a_yes_skips_a_file_that_changed_since(tmp_path, monkeypatch, change):
    """No scan has seen the change yet, so each file is checked again before it is signed."""
    room = _held(tmp_path, 40, 30)
    shown = room.sync.brake.held
    if change == "returned":
        room.write(room.names[0])
    elif change == "returned in another case":  # as on Linux: the old spelling isn't there
        old = PurePosixPath(room.names[0])  # the file's case only: its folder stays
        room.write(old.with_name(old.name.upper()).as_posix())
        monkeypatch.setattr(answer_module.os.path, "isfile", lambda path: False)
    else:
        fields = version_fields(room.names[0], ("ab" * 32, 1, False), [shown.items[0].version])
        room.content.post(room.sync.room_id, FILE_VERSION, fields)
    assert room.yes(shown) == 29
    assert room.posted() == room.names[1:30]


def test_a_file_whose_version_is_no_longer_accepted_can_be_answered(tmp_path, monkeypatch):
    """B1: the scan offered it and the yes dropped it, so no yes ever matched."""
    room = Room(tmp_path, 30)
    lost = room.sync.state.items()[0][1].version
    accepted = room.content.accepted

    def without_one(room_id, item_type):
        return [pair for pair in accepted(room_id, item_type) if pair[0].hash != lost]

    monkeypatch.setattr(room.content, "accepted", without_one)
    room.delete(room.names)
    settle(room.sync, room.content)
    assert room.yes(room.sync.brake.held) == 30


def test_one_yes_covers_only_the_list_shown(tmp_path):
    """B5: the yes also released held files that were still settling."""
    room = _held(tmp_path, 100, 60)
    shown = room.sync.brake.held
    room.delete(room.names[60:79])  # they join the hold, not yet on the list
    assert room.tick() == []
    assert room.yes(shown) == 60 and room.held() == []
    # 19 of the 40 left would go out on their own: only the hold keeps them.
    assert room.deletes(settle(room.sync, room.content)) == []
    assert room.posted() == room.names[:60] and room.held() == room.names[60:79]


def test_a_long_yes_lets_go_of_the_lock_and_stops_in_time(tmp_path, monkeypatch):
    room = _held(tmp_path, 25, 25)
    post = room.content.post
    free_between_turns = []

    def slow(*args):
        room.sync.brake.clock.now += 0.5
        return post(*args)

    monkeypatch.setattr(room.content, "post", slow)
    monkeypatch.setattr(
        answer_module.time,
        "sleep",
        lambda s: free_between_turns.append(not room.sync.lock.locked()),
    )
    assert room.yes(room.sync.brake.held) == 12  # 6 s in turns of 1 s
    assert free_between_turns == [True] * 5 and room.held() == room.names[12:]


def test_a_yes_that_cannot_post_anything_says_so(tmp_path, monkeypatch):
    room = _held(tmp_path, 25, 25)

    def refuse(*args):
        raise ItemError("no")

    monkeypatch.setattr(room.content, "post", refuse)
    with pytest.raises(HeldError, match="can't change"):
        room.yes(room.sync.brake.held)
    assert room.held() == room.names


def test_a_disk_error_part_way_says_what_went_out(tmp_path, monkeypatch):
    """It said "couldn't save, try again" although part of the list had gone."""
    room = _held(tmp_path, 25, 25)
    post = room.content.post
    left = [15]

    def fills_up(*args):
        if not left[0]:
            raise OSError("disk full")
        left[0] -= 1
        return post(*args)

    monkeypatch.setattr(room.content, "post", fills_up)
    assert room.yes(room.sync.brake.held) == 15 and room.held() == room.names[15:]
