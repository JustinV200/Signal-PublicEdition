"""The gate sends one write after one Allow on words that still hold, and nothing otherwise."""

import asyncio

import pytest

from signal_console.rooms.errors import RoomsError, daemon_down, daemon_error, daemon_timeout
from signal_console.rooms.power import (
    Denied,
    Gate,
    NoAnswer,
    Question,
    RoomLocks,
    locks,
)

ROOM = "ab" * 32
KICK = "/admin/kick"
BODY = {"room": ROOM, "member": "cd" * 32}
OTHER = {"room": ROOM, "member": "ef" * 32}


class Daemon:
    """Stands in for the raw client; `fails` makes the next write raise."""

    def __init__(self) -> None:
        self.writes: list = []
        self.fails: RoomsError | None = None

    async def write(self, path, body=None):
        self.writes.append((path, body))
        if self.fails:
            raise self.fails
        return {"also": []}


def question(member="Sam", room="Ops"):
    return Question("Kick this member?", ("Key: 1",), (f'Member: "{member}"',), (f"Room: {room}",))


def asking(*looks):
    """An `ask` giving each look in turn: a Question (about BODY), a (body, Question) pair,
    or an error to raise."""
    left = list(looks)

    async def ask():
        look = left.pop(0)
        if isinstance(look, Exception):
            raise look
        return look if isinstance(look, tuple) else (BODY, look)

    return ask


def answering(answer):
    async def confirm(title, message):
        if isinstance(answer, Exception):
            raise answer
        return answer

    return confirm


def gate_of(daemon, answer=True, **kwargs):
    return Gate(daemon, confirm=answering(answer), **kwargs)


async def test_allow_sends_the_write_once_even_after_a_rename():
    daemon = Daemon()
    body = dict(BODY)
    asked = iter([(body, question()), (BODY, question(room="Renamed"))])

    async def ask():
        return next(asked)

    async def confirm(title, message):
        body["member"] = "ef" * 32  # too late to change what was asked
        assert message == 'Key: 1\nMember: "Sam"\nRoom: Ops'
        return True

    gate = Gate(daemon, confirm=confirm)
    assert await gate.ask_then_write(KICK, ask) == {"also": []}
    assert daemon.writes == [(KICK, BODY)]


REFUSALS = [
    # (confirm's answer, the two looks, the error)
    (False, [question()], Denied),
    (1, [question()], Denied),
    (RuntimeError("dialog"), [question()], RuntimeError),
    (True, [RoomsError(409, "refused", "no")], "refused"),
    (True, [daemon_timeout()], "busy"),
    (True, [question(), question(member="Jo")], "changed_meanwhile"),
    (True, [question(), (OTHER, question())], "changed_meanwhile"),  # only the body moved
    (True, [({"room": "ops"}, question())], "refused"),
    (True, [question(), RoomsError(409, "refused", "gone")], "changed_meanwhile"),
    (True, [question(), daemon_down()], "daemon_down"),
    (True, [question(), daemon_timeout()], "busy"),
    (True, [question(), daemon_error()], "daemon_error"),
    (True, [question(), RoomsError(409, "not_ready", "wait")], "not_ready"),
    (True, [Question("t", ("x" * 2000,))], "refused"),
]


@pytest.mark.parametrize(("answer", "looks", "expected"), REFUSALS)
async def test_nothing_is_sent(answer, looks, expected):
    daemon = Daemon()
    kind = RoomsError if isinstance(expected, str) else expected
    with pytest.raises(kind) as error:
        await gate_of(daemon, answer).ask_then_write(KICK, asking(*looks))
    assert daemon.writes == []
    if kind is RoomsError:
        assert error.value.code == expected


@pytest.mark.parametrize(
    ("gate", "path"),
    [
        (Gate(confirm=answering(True)), KICK),  # the phone's: no client
        (gate_of(Daemon()), "/admin/view"),
        (gate_of(Daemon()), "/chat/send"),
        (gate_of(Daemon()), "/join/vote"),  # a plain write
        (gate_of(Daemon()), "/admin/transfer"),
    ],
)
async def test_no_dialog_opens_for_what_can_never_be_sent(gate, path):
    gate.confirm = None  # calling it would be a TypeError
    with pytest.raises(RoomsError) as error:
        await gate.ask_then_write(path, asking())
    assert error.value.code == "refused"


async def test_a_timeout_says_so_and_a_lost_reply_is_neither_done_nor_not_done():
    daemon, now = Daemon(), [0.0]

    async def nobody(title, message):
        now[0] += 120
        return False

    with pytest.raises(Denied) as denied:
        await Gate(daemon, confirm=nobody, clock=lambda: now[0]).ask_then_write(
            KICK, asking(question())
        )
    assert denied.value.body()["timedOut"] is True
    daemon.fails = daemon_timeout()
    with pytest.raises(NoAnswer) as lost:
        await gate_of(daemon).ask_then_write(KICK, asking(question(), question()))
    assert lost.value.words.startswith("Couldn't tell whether it happened.")
    assert len(daemon.writes) == 1  # never sent again


async def test_one_dialog_at_a_time_and_the_lock_is_free_while_it_is_up(monkeypatch):
    daemon, setting, answered = Daemon(), RoomLocks(), asyncio.Event()

    async def confirm(title, message):
        assert not setting.of(ROOM, KICK).locked()
        await answered.wait()
        return True

    gate = Gate(daemon, setting, confirm)
    first = asyncio.create_task(gate.ask_then_write(KICK, asking(question(), question())))
    await asyncio.sleep(0)
    with pytest.raises(RoomsError) as busy:
        await gate.ask_then_write(KICK, asking())
    assert busy.value.code == "dialog_busy"
    first.cancel()
    await asyncio.wait([first])
    assert daemon.writes == []
    answered.set()
    await gate.ask_then_write(KICK, asking(question(), question()))  # both locks came free

    looks = iter([0, 60])

    async def slow_second():
        await asyncio.sleep(next(looks))
        return BODY, question()

    monkeypatch.setattr(locks, "READ_UNDER_LOCK_S", 0.01)
    with pytest.raises(RoomsError) as slow:
        await gate.ask_then_write("/skills/approve", slow_second)
    assert (slow.value.code, len(daemon.writes)) == ("busy", 1)
