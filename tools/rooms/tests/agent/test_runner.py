"""RoomRunner: the cases the random test would only reach by luck."""

from types import SimpleNamespace

import pytest
from fakes.agent_world import World, fake_disk

from signal_rooms.agent import port, runner
from signal_rooms.agent.rules import Access
from signal_rooms.agent.state import AgentState
from signal_rooms.store import StoreError


@pytest.fixture
def world(tmp_path, monkeypatch):
    built = World(tmp_path, "a")
    fake_disk(monkeypatch, lambda: built)
    return built


def own_ask(world):
    pc = world.pcs["a"]
    return pc, world.ask(pc.key, pc.key)


@pytest.mark.parametrize(
    ("trouble", "wait_s", "words"),
    [("paused", 30, runner.PAUSED), ("occupied", 7300, runner.TOO_LATE)],
)
def test_a_late_start_never_runs_an_answered_ask(world, trouble, wait_s, words):
    pc, ask = own_ask(world)
    pc.daemon.faults.late_starts = 1  # the first start times out and arrives much later
    setattr(pc.daemon.faults, trouble, True if trouble == "paused" else 4)
    world.run(wait_s)
    assert world.answers(ask.hash) == [words]
    pc.daemon.faults.paused, pc.daemon.faults.occupied = False, 0
    pc.daemon.deliver()
    assert pc.daemon.live() == []
    assert pc.daemon.launches == []


def test_a_room_that_opens_late_keeps_its_answer(world):
    pc, ask = own_ask(world)
    world.run(10)
    (run,) = pc.daemon.live()
    pc.open_at = world.time + 60  # the run finishes before the room is open again
    pc.restart()
    world.run(55)
    assert pc.daemon.live() == [] and world.answers(ask.hash) == []
    world.run(30)
    assert world.answers(ask.hash) == [f"answer of {run}"]
    assert len(pc.daemon.launches) == 1


def test_a_start_refused_for_good_is_answered(world):
    pc, ask = own_ask(world)
    pc.daemon.faults.refuse_starts = 100
    world.run(120)
    assert world.answers(ask.hash) == [runner.STOPPED]
    assert pc.daemon.launches == []


@pytest.mark.parametrize("why", ["clear", "kick"])
def test_a_clear_or_a_kick_stops_the_run(tmp_path, monkeypatch, why):
    world = World(tmp_path, "ab")
    fake_disk(monkeypatch, lambda: world)
    pc, guest = world.pcs["a"], world.pcs["b"]
    pc.access = Access((), False, True, 1)
    owner_pays = {"runs_on": "owner", "member": None, "include": [], "exclude": []}
    world.change(settings={"payer": owner_pays})
    ask = world.ask(guest.key, pc.key)
    world.run(10)
    assert pc.daemon.live()
    if why == "clear":
        world.clear()
    else:
        world.change(members={pc.key: 0})
    world.run(10)
    assert pc.daemon.live() == [] and world.answers(ask.hash) == []


def test_an_unreadable_room_is_not_ready_rather_than_gone(tmp_path, monkeypatch):
    def unreadable(*args):
        raise StoreError("held open")

    monkeypatch.setattr(port, "get_room", unreadable)
    context = SimpleNamespace(
        state_dir=tmp_path, identity=SimpleNamespace(identity_public_key="ab" * 32)
    )
    state = AgentState(tmp_path, "cd" * 32)
    with pytest.raises(port.NotReady):
        port.LiveRoomPort(context, "cd" * 32).facts(state, 0)
    assert state.last_error == port.SETTINGS_UNREADABLE


def test_a_forgotten_room_stops_its_run_and_writes_no_more(world):
    pc, ask = own_ask(world)
    world.run(10)
    assert pc.daemon.live()
    pc.runner.retire()
    assert pc.daemon.live() == [] and pc.runner.state.unfinished() == ()
    assert AgentState(pc.runner.state._path.parents[2], pc.runner.port.room_id).rows() == {}
    world.run(10)
    assert world.answers(ask.hash) == [] and len(pc.daemon.launches) == 1
