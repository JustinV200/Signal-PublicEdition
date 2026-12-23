"""Which permissions survive what happens to a room: one read after each history.

We are A. Every case starts us as a member with every permission on, saved, and then reads once.
"""

import json

import pytest
from fakes.agreed_room import Room, Us
from fakes.rules_script import M1, NODE, OWNER, RECOVERY, A, B, C

from signal_rooms.store import room_settings

ELSEWHERE = "dd" * 32
ON, OFF = True, False


def joined(us: Us, mode: str = "full_trust") -> Room:
    room = Room(mode)
    room.join(A)
    us.save(room)
    return room


def nothing(us):
    return joined(us)


def refused_entries_of_a_plain_member(us):
    room = Room()
    room.join(B)
    room.join(A)
    us.save(room)
    kick = room.add(B, "kick", member=A)
    lower = room.add(B, "mode_change", mode="chat_only")
    assert not room.view().is_placed(kick) and not room.view().is_placed(lower)
    return room


def join_votes_reordered(us):
    room = Room()
    room.join(M1)
    room.join(B)
    request = room.add(A, "join_request", via=room.code)
    first = room.add(OWNER, "approve", request=request)
    for voter in (M1, B):  # neither saw the other's vote
        room.add(voter, "approve", on=first, request=request)
    us.save(room)
    last_vote = room.view().head
    room.add(OWNER, "code_create", on=last_vote)
    assert room.view().order[-1] != last_vote and A in room.state().members
    assert room.view().position(last_vote) < len(room.view().order) - 2  # the other vote is last
    return room


def lowered(us):
    room = joined(us)
    room.add(OWNER, "mode_change", mode="secure")
    return room


def lowered_and_raised(us):
    room = lowered(us)
    room.add(OWNER, "mode_change", mode="full_trust")
    return room


def lowered_raised_and_opted_in(us):
    room = lowered_and_raised(us)
    room.add(A, "opt_in", mode="full_trust")
    return room


def late_lowering_beside_our_opt_in(us):
    room = Room("secure")
    room.join(A)
    raised = room.add(OWNER, "mode_change", mode="full_trust")
    opt_in = room.add(A, "opt_in", mode="full_trust")
    us.save(room)
    lowering = room.add(OWNER, "mode_change", on=raised, mode="secure")
    room.add(OWNER, "mode_change", on=lowering, mode="full_trust")
    view = room.view()
    assert view.is_placed(lowering)
    if view.is_placed(opt_in):  # else it is older than the mode down, and we're asked again
        assert view.position(opt_in) < view.position(lowering)
    return room


def our_own_refused_opt_in(us):
    room = joined(us)  # already at Full trust, so this changes nothing but we did sign it
    refused = room.add(A, "opt_in", mode="full_trust")
    assert not room.view().is_placed(refused)
    return room


def settings_copied_to_another_device(us):
    room = joined(us)
    room.node = ELSEWHERE
    return room


def former_owner_writes_before_we_asked(us):
    room = Room()
    room.join(B)
    old = room.head
    e1 = room.add(OWNER, "setting")
    room.join(A)
    us.save(room)
    room.add(OWNER, "transfer", to=B, stay_manager=False)
    room.add(B, "recovery_commit")
    room.add(B, "kick", member=OWNER)
    low = room.dag.grind(OWNER, "mode_change", old, below=e1, mode="secure")
    high = room.dag.grind(OWNER, "mode_change", low, below=e1, mode="full_trust")
    assert room.view().is_placed(low) and room.view().is_placed(high)
    return room


def saved_at_secure_then_opted_in(us):
    room = joined(us, "secure")
    room.add(OWNER, "mode_change", mode="full_trust")
    room.add(A, "opt_in", mode="full_trust")
    return room


def raised_and_lowered_without_us(us):
    room = joined(us, "secure")
    room.add(OWNER, "mode_change", mode="full_trust")
    room.add(OWNER, "mode_change", mode="secure")
    return room


def we_own_it_lower_and_raise(us):
    room = Room()
    room.me = OWNER
    us.save(room)
    room.add(OWNER, "mode_change", mode="secure")
    room.add(OWNER, "mode_change", mode="full_trust")
    return room


def left_and_rejoined(us):
    room = joined(us)
    room.add(A, "leave")
    room.join(A)
    return room


def kicked_reinstated_and_rebound(us):
    room = joined(us)
    room.add(OWNER, "kick", member=A)
    room.add(OWNER, "reinstate", member=A)
    room.add(A, "device_rebind")
    return room


def ended(us):
    room = joined(us)
    room.add(OWNER, "end")
    return room


def late_reinstate_then_a_second_kick(us):
    """The override never saw the second kick, and can't undo it."""
    room = Room()
    room.join(M1)
    room.add(OWNER, "promote", member=M1)
    room.join(A)
    first_kick = room.add(OWNER, "kick", member=A)
    request = room.add(A, "join_request", via=room.code)
    room.add(M1, "override", request=request)
    us.save(room)
    room.add(OWNER, "reinstate", on=first_kick, member=A, endpoint=NODE)
    room.add(OWNER, "kick", member=A)
    assert A not in room.state().members
    return room


def device_moved_and_back(us):
    room = joined(us)
    room.add(A, "device_rebind", endpoint=ELSEWHERE)
    room.add(A, "device_rebind", endpoint=NODE)
    return room


def kick_read_then_voided(us):
    room = joined(us)
    before = room.head
    room.add(OWNER, "kick", member=A)
    assert us.read(room.agreement()) == (OFF, OFF)
    room.add(RECOVERY, "rotate_owner_key", on=before, new_key=C)
    assert A in room.state().members
    return room


@pytest.mark.parametrize(
    ("case", "membership", "mode"),
    [
        (nothing, ON, ON),
        (refused_entries_of_a_plain_member, ON, ON),
        (join_votes_reordered, ON, ON),
        (lowered, ON, OFF),
        (lowered_and_raised, ON, OFF),
        (lowered_raised_and_opted_in, ON, OFF),
        (late_lowering_beside_our_opt_in, ON, OFF),
        (our_own_refused_opt_in, ON, OFF),
        (settings_copied_to_another_device, OFF, OFF),
        (former_owner_writes_before_we_asked, ON, ON),
        (saved_at_secure_then_opted_in, ON, OFF),
        (raised_and_lowered_without_us, ON, ON),
        (we_own_it_lower_and_raise, ON, OFF),
        (left_and_rejoined, OFF, OFF),
        (kicked_reinstated_and_rebound, OFF, OFF),
        (ended, OFF, OFF),
        (late_reinstate_then_a_second_kick, OFF, OFF),
        (device_moved_and_back, OFF, OFF),
        (kick_read_then_voided, OFF, OFF),
    ],
    ids=lambda value: getattr(value, "__name__", None),
)
def test_what_survives(tmp_path, monkeypatch, case, membership, mode):
    monkeypatch.setattr(room_settings, "write_json_atomic", _write)
    us = Us(tmp_path)
    room = case(us)
    assert us.read(room.agreement()) == (membership, mode)


def test_a_room_that_is_not_open_reads_off_and_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(room_settings, "write_json_atomic", _write)
    us = Us(tmp_path)
    joined(us)
    saved = us.file()
    assert us.read(None) == (OFF, OFF)
    assert us.file() == saved


def _write(path, data):
    """An atomic owner-only write runs icacls, too slow for this many."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
