"""Starting a direct message: requests sign nothing, double starts settle, rooms are required."""

import pytest

from signal_rooms.dm import accept, end_dm, open_dm, waiting
from signal_rooms.dm.requests import load_requests
from signal_rooms.membership.join import JoinError


def _request(world, name):
    deps = world.deps(name)
    return load_requests(deps.state_dir, deps.clock())[0]


def test_a_request_signs_nothing_and_open_accepts_it(make_world):
    world = make_world()
    room = world.open("a", "b")
    world.tick("b")  # the worker never accepts for a person
    assert [r["person"] for r in world.requests("b")] == [world.key("a")]
    assert world.dms("b") == [] and world.dms("a")[0]["state"] == "waiting"
    assert world.open("b", "a") == room
    world.cluster.settle()
    for name in "ab":
        assert [(d["room"], d["state"]) for d in world.dms(name)] == [(room, "open")]
    assert world.requests("b") == []
    assert accept(world.deps("b"), _fake_again(world, room))["room"] == room  # safe to repeat


def _fake_again(world, room):
    """The request as b had it, for a second accept."""
    cluster = world.cluster
    create = cluster["b"].engine.rooms.get(room).log.get(room).to_json()
    return {"room": room, "create": create, "author": world.key("a"),
            "node": cluster["a"].signer.node, "via_room": cluster.room_id}  # fmt: skip


@pytest.mark.parametrize("ticks", ["ab", "ba"])
def test_a_double_start_ends_in_one_open_direct_message(make_world, ticks):
    world = make_world()
    cluster = world.cluster
    cluster.offline("b")  # neither card arrives
    first = world.open("a", "b")
    cluster.online("b")
    cluster.offline("a")
    second = world.open("b", "a")
    cluster.online("a")
    assert first != second
    for name in ticks + "abab":
        world.tick(name)
    for name in "ab":
        rows = world.dms(name)
        assert [(d["room"], d["state"], d["older"]) for d in rows] == [
            (min(first, second), "open", [])
        ]
        assert world.requests(name) == []


def test_starting_again_after_an_end_gives_one_row_with_the_old_one(make_world):
    world = make_world()
    first = world.open("a", "b")
    world.open("b", "a")
    world.cluster.settle()
    end_dm(world.deps("a"), first, block=False)
    world.cluster.settle()
    assert [d["state"] for d in world.dms("b")] == ["ended"]
    world.now += 1
    second = world.open("a", "b")
    world.open("b", "a")
    world.cluster.settle()
    for name in "ab":
        rows = world.dms(name)
        assert [(d["room"], d["state"], d["older"]) for d in rows] == [(second, "open", [first])]


def test_only_people_from_a_shared_room(make_world):
    world = make_world(strangers="d")
    for key in (world.key("d"), world.key("a")):
        with pytest.raises(JoinError):
            open_dm(world.deps("a"), key)
    assert world.dms("a") == []


def test_an_accept_during_a_tick_leaves_the_direct_message_open(make_world, monkeypatch):
    world = make_world("abc")
    world.open("a", "b")
    room = world.open("a", "c")
    send = waiting.send_card

    def accepted_while_sending(*args):
        monkeypatch.setattr(waiting, "send_card", send)
        world.open("c", "a")  # c's join reaches a while b's card is still going out
        world.cluster.settle()
        send(*args)

    monkeypatch.setattr(waiting, "send_card", accepted_while_sending)
    world.tick("a")
    for name, other in (("a", "c"), ("c", "a")):
        rows = [d for d in world.dms(name) if d["person"] == world.key(other)]
        assert [(d["room"], d["state"]) for d in rows] == [(room, "open")]


def test_a_start_older_than_the_resend_limit_still_meets_a_later_one(make_world):
    world = make_world()
    cluster = world.cluster

    def start(name, other, fits):
        """Start again until the random room id `fits`."""
        room = world.open(name, other)
        while not fits(room):
            end_dm(world.deps(name), room, block=False)
            room = world.open(name, other)
        return room

    cluster.offline("b")
    first = start("a", "b", lambda room: room < "4")
    cluster.online("b")
    cluster.offline("a")
    world.now += 15 * 86400  # past the time a card is sent again
    start("b", "a", lambda room: room > first)
    cluster.online("a")
    for name in "baba":
        world.tick(name)
    for name in "ab":
        assert [(d["room"], d["state"]) for d in world.dms(name)] == [(first, "open")]
