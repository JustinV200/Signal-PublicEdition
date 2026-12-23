"""A cancelled request: it leaves the other person's list, and accepting it is refused."""

import pytest

from signal_rooms.dm import end_dm
from signal_rooms.dm.start import send_card
from signal_rooms.membership.join import JoinError, call_rpc, shared_people


def test_a_cancelled_request_leaves_their_list_even_when_the_card_comes_late(make_world):
    world = make_world("abc")
    room = world.open("a", "b")
    assert world.requests("b")
    a = world.deps("a")
    end_dm(a, room, block=False)
    for _ in range(2):  # the second time, a card that was still on its way has just arrived
        world.tick("b")
        assert world.requests("b") == []
        send_card(a, room, shared_people(a, {a.own_key})[world.key("b")])
    c = world.deps("c")  # someone else in the shared room learns nothing by asking
    person = shared_people(c, {c.own_key})[world.key("a")]
    asked = call_rpc(c, person["node"], person["via_room"], "dm_cancelled", {"room": room})
    assert asked == {"cancelled": False}


def test_accepting_a_cancelled_request_is_refused(make_world):
    world = make_world()
    room = world.open("a", "b")
    world.cluster.offline("b")
    end_dm(world.deps("a"), room, block=False)
    world.cluster.online("b")
    with pytest.raises(JoinError, match=r"^They cancelled this request\.$"):
        world.open("b", "a")
    assert world.requests("b") == [] and world.dms("b") == []
