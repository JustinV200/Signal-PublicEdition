"""Which requests and help count: only those signed by the member who may say them."""

import pytest
from chat.records import rec

from signal_rooms.chat.thread import build_thread

A, B, C = "aa" * 32, "bb" * 32, "cc" * 32
ASK = "c1".ljust(64, "0")


def item(name, author, aseq, fields):
    record = rec(name, author, aseq, 10 + aseq, "agent")
    return record, fields


def request(name, author=B, aseq=2, to=C):
    return item(name, author, aseq, {"kind": "request", "ask": ASK, "to": to, "text": "do"})


def help_(name, author=C, aseq=1, of="d1"):
    return item(name, author, aseq, {"kind": "help", "request": of.ljust(64, "0"), "text": "ok"})


ASKING = item("c1", A, 1, {"kind": "ask", "text": "why", "runner": B})
FIVE = [request(f"d{n}", aseq=n + 1) for n in range(1, 6)]


@pytest.mark.parametrize(
    ("pairs", "counted"),
    [
        ([request("d1"), help_("e1")], ["d1", "e1"]),
        ([request("d1", author=C, to=A), help_("e1", author=A)], []),  # not the ask's runner
        ([request("d1", to=B)], []),  # to themself
        ([request("d1"), help_("e1", author=A)], ["d1"]),  # not the one asked
        (FIVE, ["d1", "d2", "d3", "d4"]),
        ([request("d1"), help_("e1"), help_("e2", aseq=2)], ["d1", "e1"]),
        ([help_("e1")], []),  # no request
    ],
)
def test_only_the_named_people_count(pairs, counted):
    thread = build_thread([ASKING, *pairs])
    shown = [m for m in thread.messages if m.kind != "ask"]
    assert sorted(m.hash[:2] for m in shown) == counted
    assert all(m.ask == ASK for m in shown)
