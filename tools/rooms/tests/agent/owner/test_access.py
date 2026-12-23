"""This owner's choices: turning on needs the current rev, turning off always works."""

import pytest
from fakes.agreed_room import Room
from fakes.rules_script import OWNER

from signal_rooms.agent.owner import (
    CHANGED_MEANWHILE,
    AccessChange,
    AccessRefused,
    check_picks,
    read_access,
    set_access,
)
from signal_rooms.store import RoomEntry, add_room, update_room

ROOM = "ef" * 32


def engine_of(room: Room):
    engine = room.engine()
    engine.rooms[ROOM] = engine.rooms.pop("room")
    return engine


@pytest.fixture
def ours(tmp_path):
    room = Room()
    room.join(room.me)
    add_room(tmp_path, RoomEntry(ROOM, "Team", str(tmp_path), "member", 1))
    return room, tmp_path


def everything(rev: int) -> AccessChange:
    return AccessChange(("Read",), True, True, rev)


def test_a_late_turn_on_is_refused(ours):
    room, state_dir = ours
    rev = read_access(engine_of(room), state_dir, ROOM).rev
    set_access(engine_of(room), state_dir, ROOM, AccessChange(room_full_auto=False))
    for _ in range(2):  # the second time after a "restart": a fresh engine
        with pytest.raises(AccessRefused, match=CHANGED_MEANWHILE):
            set_access(engine_of(room), state_dir, ROOM, everything(rev))
    assert read_access(engine_of(room), state_dir, ROOM).room_full_auto is False


def test_a_rejoin_forgets_picks_full_auto_and_consent(ours):
    room, state_dir = ours
    rev = read_access(engine_of(room), state_dir, ROOM).rev
    set_access(engine_of(room), state_dir, ROOM, everything(rev))
    room.add(OWNER, "kick", member=room.me)
    room.join(room.me)
    access = read_access(engine_of(room), state_dir, ROOM)
    assert (access.tool_picks, access.room_full_auto, access.contribute) == ((), False, False)
    assert access.rev > rev


@pytest.mark.parametrize("status", ["member", "removed"])
def test_turning_off_works_when_the_room_isnt_open(ours, status):
    room, state_dir = ours
    set_access(
        engine_of(room),
        state_dir,
        ROOM,
        everything(read_access(engine_of(room), state_dir, ROOM).rev),
    )
    update_room(state_dir, ROOM, status=status)
    closed = room.engine()
    closed.rooms.clear()
    access = set_access(closed, state_dir, ROOM, AccessChange(contribute=False))
    assert (access.contribute, access.room_full_auto, access.tool_picks) == (False, False, ())


@pytest.mark.parametrize(
    ("picks", "ok"),
    [
        (["Read", "Shell", "mcp__mail__*", "mcp__mail__mail_read"], True),
        (["mcp__*"], False),
        (["mcp____*"], False),
        (["mcp__sessions__x"], False),
        (["Read", "Read"], False),
        ([f"T{n}" for n in range(65)], False),
    ],
)
def test_picks(picks, ok):
    if ok:
        assert check_picks(picks) == tuple(picks)
    else:
        with pytest.raises(AccessRefused):
            check_picks(picks)
