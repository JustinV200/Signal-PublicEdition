"""`agent_offer`: the first member who agrees runs it, and a place is offered once."""

from types import SimpleNamespace

import pytest

from signal_rooms.agent import offer
from signal_rooms.agent.rules import Access, Facts
from signal_rooms.code.bundle.transfer.link import TransferError
from signal_rooms.log.rules import RoomState
from signal_rooms.sync import PeerKind

ME, YES, NO, AWAY = ("0a" * 32, "0b" * 32, "0c" * 32, "0d" * 32)


def find(monkeypatch, answers, allowed):
    def rpc(link, node, room_id, method, args, timeout_ms):
        answer = answers[node]
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(offer, "rpc", rpc)
    engine = SimpleNamespace(
        link=lambda: object(),
        own_node="mine",
        ticker=SimpleNamespace(is_offline=lambda node: node == AWAY),
    )
    peers = {k: SimpleNamespace(kind=PeerKind.MEMBER, key=k, node=k) for k in (YES, NO, AWAY)}
    room = SimpleNamespace(room_id="ab" * 32, peers=peers)
    return offer.find_runner(engine, room, ME, allowed)


def test_the_first_member_who_agrees_runs_it(monkeypatch):
    answers = {YES: {"ok": True}, NO: TransferError("hostile words"), AWAY: {"ok": True}}
    assert find(monkeypatch, answers, [ME, YES, NO, AWAY]) == YES
    with pytest.raises(offer.AgentRefused) as refused:
        find(monkeypatch, answers, [NO, AWAY])
    assert str(refused.value).endswith("machine said no.")
    with pytest.raises(offer.AgentRefused, match=offer.NOBODY):
        find(monkeypatch, answers, [AWAY])


def test_one_place_isnt_offered_twice():
    state = RoomState("ab" * 32, owner=ME, members={ME: 0, YES: 1, NO: 2}, mode="full_trust")
    state = type(state)(**{**state.__dict__, "settings": {"payer": {
        "runs_on": "owner", "member": None, "include": [], "exclude": []}}})  # fmt: skip
    offers = offer.Offers(clock=lambda: 1000, monotonic=lambda: 0)
    access = Access((), False, True, 0)
    offers.publish("room", Facts(ME, state, True, False, access, (NO, NO, NO), (), 1000))

    def ask(key, now=1000):
        return offers.handle({"now": now}, SimpleNamespace(key=key, room_id="room"))

    with pytest.raises(ValueError, match="differ by 10 minutes"):
        ask(YES, now=1600)
    assert ask(YES) == {"ok": True} and ask(YES) == {"ok": True}  # their own hold never counts
    with pytest.raises(ValueError, match="busy"):
        ask(NO)
