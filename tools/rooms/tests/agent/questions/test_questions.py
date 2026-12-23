"""Questions to the asker and the asker's stop, across installs in memory.

A asks and, in the question tests, B runs. C is a bystander."""

from types import SimpleNamespace

import pytest
from agent.test_requests import make as make_help
from agent.test_requests import run_until, script, starts
from fakes.agent_world import World, fake_disk

from signal_rooms.agent import runner
from signal_rooms.agent.questions import relay
from signal_rooms.agent.rules import Access
from signal_rooms.chat import MAX_ASKED
from signal_rooms.chat.agent import without_forged
from signal_rooms.sessions_cli import Run

QUESTIONS = [
    {"question": "which?", "header": "", "options": ["a", "b"], "multi": False, "recommended": None}
]


def of_kind(world, kind):
    return [i.message for i in world.items if i.message.kind == kind]


def make(tmp_path, monkeypatch):
    """A owns the room, pays and runs B's asks; its agent asks one question first."""
    world = World(tmp_path, "abc")
    fake_disk(monkeypatch, lambda: world)
    a = world.pcs["a"]
    world.change(
        settings={"payer": {"runs_on": "owner", "member": None, "include": [], "exclude": []}}
    )
    a.access = Access((), False, True, 1)
    a.daemon.ask_with = lambda spec: QUESTIONS
    a.daemon.answer_with = lambda spec: "done"
    return world


@pytest.mark.parametrize(
    ("kind", "signer", "counts"),
    [
        ("stop", "a", True),
        ("stop", "b", False),
        ("stop", "c", False),
        ("question", "b", True),
        ("question", "a", False),
        ("question", "c", False),
        ("answer", "a", True),
        ("answer", "b", False),
        ("answer", "c", False),
    ],
)
def test_who_counts(tmp_path, kind, signer, counts):
    world = World(tmp_path, "abc")
    keys = {name: pc.key for name, pc in world.pcs.items()}
    ask = world.ask(keys["a"], keys["b"])
    extra = {"q": "q-00000001", "questions": QUESTIONS}
    asked = world.sign(keys["b"], "question", None, ask=ask.hash, extra=extra)
    if kind == "answer":
        item = world.sign(keys[signer], kind, None, extra={"question": asked.hash, "answers": None})
    else:
        extra = extra | {"q": "q-00000002"} if kind == "question" else None
        item = world.sign(keys[signer], kind, None, ask=ask.hash, extra=extra)
    kept = {m.hash for m in without_forged([i.message for i in world.items])}
    assert (item.hash in kept) is counts


def test_question_round_trip(tmp_path, monkeypatch):
    world = make(tmp_path, monkeypatch)
    a, b, c = (world.pcs[n] for n in "abc")
    ask = world.ask(b.key, a.key)
    world.run(30)
    (asked,) = of_kind(world, "question")
    card = b.daemon.cards[asked.hash]
    assert (card["asker_key"], card["ask"]) == (a.key, ask.hash)
    assert a.daemon.cards == {} and c.daemon.cards == {}
    b.daemon.picks[asked.hash] = {"1": "b"}
    able = world.able
    world.able = lambda key: key != b.key and able(key)  # b may not post for a while
    world.run(12)
    assert of_kind(world, "answer") == []
    world.able = able
    world.run(100)
    assert world.answers(ask.hash) == ["done"]
    assert [m.extra["answers"] for m in of_kind(world, "answer")] == [{"1": "b"}]
    assert [r.got for r in a.daemon.records.values()] == [{"1": "b"}]


@pytest.mark.parametrize("who", ["a", "b"])
def test_question_survives_restarts(tmp_path, monkeypatch, who):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    world.ask(b.key, a.key)
    world.run(30)
    world.pcs[who].restart()
    world.run(30)
    (asked,) = of_kind(world, "question")
    b.daemon.picks[asked.hash] = None
    world.run(10)
    world.pcs[who].restart()
    world.run(100)
    assert len(of_kind(world, "question")) == 1 and len(of_kind(world, "answer")) == 1


@pytest.mark.parametrize("kicked", ["asker", "runner"])
def test_kick_closes_questions(tmp_path, monkeypatch, kicked):
    world = make(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    if kicked == "runner":  # the owner cannot be kicked: B runs A's ask instead
        payer = {"runs_on": "member", "member": b.key, "include": [], "exclude": []}
        world.change(settings={"payer": payer}, managers=frozenset({b.key}))
        b.access, b.signed_payer = a.access, True
        b.daemon.ask_with = a.daemon.ask_with
        a, b = b, a
    world.ask(b.key, a.key)
    world.run(30)
    assert b.daemon.polls
    gone = (b if kicked == "asker" else a).key
    world.change(members={k: n for k, n in world.state.members.items() if k != gone})
    world.run(30)
    polled = len(b.daemon.polls)
    world.run(60)
    if kicked == "asker":  # the run stops
        assert a.daemon.live() == []
    else:  # the runner is gone: nothing is polled any more
        assert len(b.daemon.polls) == polled


@pytest.mark.parametrize("when", ["waiting", "running", "helping", "second_run"])
def test_stop(tmp_path, monkeypatch, when):
    world = make_help(tmp_path, monkeypatch)
    a, b = world.pcs["a"], world.pcs["b"]
    a.daemon.duration = b.daemon.duration = 500
    if when in ("helping", "second_run"):
        script(world, "a")
    ask = world.ask(a.key, a.key)
    if when == "waiting":
        world.run(10)
        ask = world.ask(a.key, a.key, "next")
        world.run(10)
    elif when == "helping":
        run_until(world, b.daemon.live, 1200)
    elif when == "second_run":
        run_until(world, lambda: len(starts(a)) == 2, 1800)
    else:
        world.run(20)
    before = len(a.daemon.launches)
    world.sign(a.key, "stop", None, ask=ask.hash)
    world.run(60)
    assert world.answers(ask.hash) == [runner.STOPPED]
    assert b.daemon.live() == []
    world.run(900)
    assert len(a.daemon.launches) == before  # nothing starts later
    assert world.answers(ask.hash) == [runner.STOPPED]


@pytest.mark.parametrize(
    ("questions", "asked_before"), [(None, 0), (QUESTIONS, MAX_ASKED)], ids=["too_big", "sixth"]
)
def test_a_question_that_cannot_be_posted_is_skipped(questions, asked_before):
    thread = [
        SimpleNamespace(kind="question", ask="ask", extra={"q": n}) for n in range(asked_before)
    ]
    port = SimpleNamespace(room_id="room", agent_thread=lambda: thread)  # no post: none is made
    skipped = []
    sessions = SimpleNamespace(answer=lambda *args: skipped.append(args))
    run = Run("asking", "", None, {"q": "q-00000001", "questions": questions})
    relay(port, sessions, "ask", "run", run)
    assert skipped == [("room", "run", "q-00000001", None)]
