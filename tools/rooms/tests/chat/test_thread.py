"""Thread order, skipping unreadable items, and paging."""

import itertools
from functools import partial
from types import SimpleNamespace

import pytest
from chat.records import pair, rec

from signal_rooms.chat import ChatError, page
from signal_rooms.chat.order import RoomOrder
from signal_rooms.chat.thread import build_thread
from signal_rooms.checks import MAX_SAFE_INT
from signal_rooms.presence.receipts import Mark, batch_fields, parse_batch
from signal_rooms.sync import ClearMark

A, B = "aa" * 32, "bb" * 32
NOW = 1_800_000_000


def settler(state_dir):
    """The real thread order, on a PC whose clock says NOW."""
    return partial(RoomOrder(state_dir, lambda: NOW).settle, "ee" * 32)


def test_order_keeps_author_chains_and_ignores_arrival():
    items = [pair("a1", A, 1, 100), pair("a2", A, 2, 90), pair("b1", B, 1, 95)]
    for permutation in itertools.permutations(items):
        names = [m.hash[:2] for m in build_thread(permutation).messages]
        assert names == ["b1", "a1", "a2"]  # A's clock went back, A2 stays after A1


def test_unreadable_skipped_and_compact_noted():
    pairs = [
        pair("a1", A, 1, 10),
        (rec("a2", A, 2, 11), {"text": "x", "extra": 1}),
        (rec("a3", A, 3, 12, "compact"), {"anything": 1}),
    ]
    thread = build_thread(pairs)
    assert thread.skipped == 1
    assert [(m.kind, m.text) for m in thread.messages] == [("chat", "hi"), ("compact", None)]


def test_paging_walks_back_once_each(tmp_path):
    pairs = [pair(f"{i:03d}", A if i % 2 else B, i, NOW - 200 + i // 3) for i in range(120)]
    # A third member's lines, all dated far ahead: each is placed with its own count.
    pairs += [pair(f"m{i}", "cc" * 32, i, MAX_SAFE_INT) for i in range(9)]
    thread = build_thread(pairs, settler=settler(tmp_path))
    assert sum(m.order_n > 0 for m in thread.messages) > 5
    seen, before = [], None
    while True:
        result = page(thread, before, 50)
        seen = list(result.messages) + seen
        before = result.next
        if before is None:
            break
        assert len(before) <= 100  # the daemon's and console's cap
    assert seen == list(thread.messages)
    with pytest.raises(ChatError):
        page(thread, "nonsense", 50)


ASK = "c1".ljust(64, "0")


def agent(name, author, fields, head="before"):
    record = rec(name, author, int(name[1:], 16), 10, "agent")
    record.body["head"] = head
    return record, fields


def ask_pair(head="before"):
    return agent("c1", A, {"kind": "ask", "text": "why", "runner": B}, head)


def reply_pair(author=B, ask=ASK, asker=A, head="before"):
    return agent("c2", author, {"kind": "reply", "text": "so", "ask": ask, "asker": asker}, head)


@pytest.mark.parametrize(
    "forged",
    [{"author": A}, {"asker": B}, {"ask": "ff" * 32}],
    ids=["wrong-author", "wrong-asker", "unknown-ask"],
)
def test_forged_replies_are_skipped(forged):
    thread = build_thread([ask_pair(), reply_pair(**forged)])
    assert [m.kind for m in thread.messages] == ["ask"] and thread.skipped == 1
    assert len(build_thread([reply_pair(), ask_pair()]).messages) == 2  # the honest one


def test_clear_starts_a_new_thread_and_keeps_the_old_one():
    segments = SimpleNamespace(current=1, of=lambda head: {"before": 0, "after": 1}[head])
    new = agent("c3", A, {"kind": "ask", "text": "again", "runner": A}, "after")
    # The reply was signed after the Clear; it still belongs with its ask.
    thread = build_thread([ask_pair(), reply_pair(head="after"), new], segments)
    assert [m.text for m in thread.messages] == ["again"]
    assert [[m.text for m in old] for old in thread.archived] == [["why", "so"]]
    mark = ClearMark("dd" * 32, A, 1, 5)
    noted = build_thread([pair("a1", A, 1, 10)], marks=[mark])
    assert [(m.kind, m.ts) for m in noted.messages] == [("clear", 5), ("chat", 10)]
    assert noted.messages[0].aseq != noted.messages[1].aseq


def test_a_clear_with_the_largest_seq_still_pages_and_takes_a_receipt():
    mark = ClearMark("dd" * 32, A, MAX_SAFE_INT, 10)
    thread = build_thread([pair("a1", A, 1, 5), pair("b1", B, 1, 20)], marks=[mark])
    first = page(thread, None, 2)
    assert [m.kind for m in page(thread, first.next, 2).messages] == ["chat"]
    note = first.messages[0]
    read = Mark("chat", note.author, note.aseq)
    assert note.kind == "clear" and parse_batch(batch_fields([read])) == [read]


def test_a_falsely_dated_clear_doesnt_pin_its_note(tmp_path):
    mark = ClearMark("dd" * 32, A, 1, MAX_SAFE_INT)
    order = settler(tmp_path)
    build_thread([pair("a1", A, 1, NOW - 10)], marks=[mark], settler=order)
    later = [pair("a1", A, 1, NOW - 10), pair("b1", B, 1, NOW + 1)]
    thread = build_thread(later, marks=[mark], settler=order)
    assert [m.kind for m in thread.messages] == ["chat", "clear", "chat"]
    assert thread.messages[1].placed_ts == NOW
