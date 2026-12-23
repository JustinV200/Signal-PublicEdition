"""One member's room agent asking another's PC, across two or three installs in memory.

In every test A owns the room and B is asked for help."""

import json
import threading
from types import SimpleNamespace

import pytest
from fakes.agent_world import World, fake_disk
from fakes.agent_world.world import ROOM, Crash

from signal_rooms.agent import RoomAgent
from signal_rooms.agent.port import ids
from signal_rooms.agent.requests import helping
from signal_rooms.agent.rules import Access
from signal_rooms.agent.state import AgentState
from signal_rooms.daemon.workers.agent import AgentWorker

PICKS = Access(("Write",), False, None, 1)


def make(tmp_path, monkeypatch, names="ab", mode="full_trust"):
    world = World(tmp_path, names, mode)
    fake_disk(monkeypatch, lambda: world)
    for name in names[1:]:
        pc = world.pcs[name]
        pc.access = PICKS
        pc.daemon.answer_with = lambda spec, name=name: f"{name} did it"
    return world


def script(world, runner, targets=("b",)):
    """The runner's first run asks `targets`; its second run answers "final"."""
    short = ids(world.state.members)

    def answer(spec):
        if "request_results" in spec.text:
            return "final"
        blocks = [
            "```signal-request\n"
            + json.dumps({"to": short[world.pcs[t].key], "text": "job"})
            + "\n```"  # fmt: skip
            for t in targets
        ]
        return "\n".join(["draft", *blocks])

    world.pcs[runner].daemon.answer_with = answer


def of_kind(world, kind):
    return [i.message for i in world.items if i.message.kind == kind]


def starts(pc):
    return [run for call, run in pc.daemon.calls if call == "start"]


def run_until(world, done, seconds=900):
    for _ in range(seconds // 5):
        world.run(5)
        if done():
            return
    raise AssertionError("never happened")


def test_help_reaches_the_final_reply(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    script(world, "a")
    ask = world.ask(a.key, a.key)
    world.run(400)
    assert world.answers(ask.hash) == ["final"]
    (helped,) = b.daemon.launches
    assert (helped.lane, helped.text, helped.from_member) == ("request", "job", a.key)
    second = a.daemon.launches[1].text
    line, frame = second.split("\n")
    assert "b did it" not in line and "b did it" in frame and '"draft": "draft"' in frame
    assert frame.count("<") == 2


def test_nothing_runs_with_default_settings(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    b.access = Access((), False, None, 0)
    script(world, "a")
    ask = world.ask(a.key, a.key)
    world.run(300)
    assert starts(b) == [] and world.answers(ask.hash) == ["final"]
    assert [m.text for m in of_kind(world, "help")] == [helping.NOT_SHARED]


@pytest.mark.parametrize(
    ("access", "expected"),
    [(PICKS, (("Write",), False)), (Access(("Write",), True, None, 1), ((), True))],
)
def test_only_the_picked_tools(tmp_path, monkeypatch, access, expected):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    b.access = access
    script(world, "a")
    world.ask(a.key, a.key)
    world.run(120)
    (spec,) = b.daemon.launches
    assert (spec.policy.picks, spec.policy.full_auto) == expected
    assert (spec.lane, spec.from_member) == ("request", a.key)


@pytest.mark.parametrize("when", ["before_start", "working", "done_not_posted"])
def test_one_request_runs_once(tmp_path, monkeypatch, when):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    script(world, "a")
    b.online = False
    world.ask(a.key, a.key)
    run_until(world, lambda: of_kind(world, "request"))
    b.online = True
    if when != "before_start":
        run_until(world, b.daemon.live)
        b.online = when == "working"
        world.time += 0 if when == "working" else 100
    b.restart()
    b.online = True
    world.run(200)
    assert len(starts(b)) == 1
    expected = helping.UNFINISHED if when == "working" else "b did it"
    assert [m.text for m in of_kind(world, "help")] == [expected]


@pytest.mark.parametrize("when", ["half_posted", "waiting", "second_run"])
def test_a_restart_of_the_asker(tmp_path, monkeypatch, when):
    world = make(tmp_path, monkeypatch, "abc")
    a = world.pcs["a"]
    script(world, "a", ("b", "c"))
    ask = world.ask(a.key, a.key)
    if when == "half_posted":
        post = a.runner.port.post

        def post_then_die(item_type, fields):
            post(item_type, fields)
            raise Crash

        a.runner.port.post = post_then_die
    elif when == "waiting":
        run_until(world, lambda: len(of_kind(world, "request")) == 2)
        a.restart()
    else:
        run_until(world, lambda: len(a.daemon.launches) == 2)
        a.restart()
    world.run(500)
    assert len(of_kind(world, "request")) == 2
    assert world.answers(ask.hash) == ["final"] and len(starts(a)) == 2


@pytest.mark.parametrize("why", ["sender", "asker", "helper", "clear", "picks"])
def test_a_kick_stops_it(tmp_path, monkeypatch, why):
    world = make(tmp_path, monkeypatch, "abc")
    a, b, c = (world.pcs[n] for n in "abc")
    a.access = Access((), False, True, 1)
    owner_pays = {"runs_on": "owner", "member": None, "include": [], "exclude": []}
    world.change(settings={"payer": owner_pays})
    script(world, "a")
    world.ask(c.key, a.key)  # C asks, A runs and sends the request
    run_until(world, b.daemon.live)
    (run,) = b.daemon.live()
    gone = {"sender": a, "asker": c, "helper": b}.get(why)
    if gone:
        world.change(members={k: n for k, n in world.state.members.items() if k != gone.key})
    elif why == "clear":
        world.clear()
    else:
        b.access = Access(("Read",), False, None, 2)
    world.run(30)
    assert b.daemon.live() == [] and ("stop", run) in b.daemon.calls
    assert starts(b) == [run]
    words = [m.text for m in of_kind(world, "help")]
    assert words == ([helping.UNFINISHED] if why == "picks" else [])


@pytest.mark.parametrize(("trouble", "state"), [("offline", "offline"), ("silent", "no answer")])
def test_a_silent_or_offline_member(tmp_path, monkeypatch, trouble, state):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    if trouble == "offline":
        b.online = False
    else:
        b.helper.tick = lambda facts: None
    script(world, "a")
    ask = world.ask(a.key, a.key)
    world.run(900)
    assert world.answers(ask.hash) == ["final"]
    assert f'"state": "{state}"' in a.daemon.launches[1].text


def test_a_member_back_online_does_not_hold_the_answer(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    b.online = False
    script(world, "a")
    ask = world.ask(a.key, a.key)
    run_until(world, lambda: len(a.daemon.launches) == 2)
    b.online, b.helper.tick = True, lambda facts: None  # back, and it never answers
    world.run(90)
    assert world.answers(ask.hash) == ["final"]


def test_modes(tmp_path, monkeypatch):
    """A read-only agent posts no requests, and a request that arrives anyway runs nothing."""
    world = make(tmp_path, monkeypatch, mode="read_only_agent")
    a, b = world.pcs["a"], world.pcs["b"]
    script(world, "a")
    ask = world.ask(a.key, a.key)
    world.run(200)
    assert not of_kind(world, "request") and world.answers(ask.hash)[0].startswith("draft")
    world.sign(a.key, "request", "job", ask=ask.hash, runner=b.key)
    world.run(100)
    assert starts(b) == [] and not of_kind(world, "help")


def test_forgetting_a_room_stops_the_second_run(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a = world.pcs["a"]
    script(world, "a")
    a.daemon.duration = 500
    world.ask(a.key, a.key)
    run_until(world, lambda: len(starts(a)) == 2, 1800)
    a.runner.retire()
    assert a.daemon.live() == []


def test_forgetting_a_room_stops_a_help_run_and_leaves_nothing(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    script(world, "a")
    b.daemon.duration = 500
    world.ask(a.key, a.key)
    run_until(world, lambda: b.daemon.live())
    identity = SimpleNamespace(identity_public_key=b.key)
    context = SimpleNamespace(identity=identity, state_dir=b.state_dir, components={})
    agent = RoomAgent(context, b.daemon)
    agent._runners[ROOM], agent._helpers[ROOM] = b.runner, b.helper
    world.change(members={a.key: 0})  # b is removed, then forgets the room
    agent.forget_room(ROOM)
    assert b.daemon.live() == [] and agent.helping() == set()
    # A help thread still alive, or a later pass, makes nothing anew.
    AgentWorker(context, agent)._follow_help(ROOM, threading.Event())
    assert agent.helper(ROOM) is None and agent.runner(ROOM) is b.runner
    assert AgentState(b.state_dir, ROOM).rows() == {}
