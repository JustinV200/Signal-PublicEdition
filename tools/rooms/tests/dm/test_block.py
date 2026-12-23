"""A blocked person's cards are answered as usual and shown nowhere."""

import pytest

from signal_rooms.dm import block_person, end_dm
from signal_rooms.membership import admin
from signal_rooms.membership.admin import AdminError
from signal_rooms.membership.join import (
    InviteKeys,
    create_room,
    describe_cards,
    invite_person,
)
from signal_rooms.store import is_blocked


@pytest.mark.parametrize("blocked", [False, True])
def test_a_block_covers_dm_and_invite_cards(make_world, blocked):
    world = make_world()
    block_person(world.deps("b"), world.key("a"), blocked)
    world.open("a", "b")
    other = create_room(world.deps("a"), "Second", "chat_only").room
    sent = invite_person(world.deps("a"), InviteKeys(), other, world.key("b"))
    assert sent["delivered"] is True  # the sender sees no difference
    assert len(world.requests("b")) == (0 if blocked else 1)
    assert len(describe_cards(world.deps("b"))) == (0 if blocked else 1)


def test_the_block_is_saved_when_the_leave_fails(make_world, monkeypatch):
    world = make_world()
    room = world.open("a", "b")

    def refuse(*args, **kwargs):
        raise AdminError("no")

    monkeypatch.setattr(admin, "leave_room", refuse)
    with pytest.raises(AdminError):
        end_dm(world.deps("a"), room, block=True)
    assert is_blocked(world.deps("a").state_dir, world.key("b"))
