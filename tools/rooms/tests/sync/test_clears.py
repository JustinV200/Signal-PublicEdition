"""Which side of a Clear a signed head falls on, the same on every replica."""

import random
from types import SimpleNamespace

from fakes.content_room import ContentRoom, pub
from fakes.rules_script import FAKE_HOOKS, NODE

from signal_rooms.content import LogView
from signal_rooms.log.order import replay
from signal_rooms.log.rules import RoomRules
from signal_rooms.sync import ClearMark, Segments, clear_marks, room_segments


def forked_room():
    """A room with a Clear, and heads before, after, concurrent with it and dropped after it."""
    room = ContentRoom()
    room.join(room.a)
    before = room.head
    clear = room.clear()
    room.set_mode("secure")
    heads = {
        "before": before,
        "clear": clear,
        "after": room.head,
        "concurrent": room.log.add(pub(room.a), "device_rebind", before, endpoint=NODE),
        # A member can't change the mode, so the replay drops these two.
        "dropped-after": room.log.add(pub(room.a), "mode_change", clear, mode="full_trust"),
        "dropped-before": room.log.add(pub(room.a), "mode_change", before, mode="chat_only"),
        # Nor may a plain member Clear: dropped, so it starts no stretch.
        "member-clear": room.log.add(pub(room.a), "clear", room.head),
    }
    return room, heads


def test_segments_follow_the_signed_head():
    room, heads = forked_room()
    marks, segments = room_segments(room.open_room())
    assert [m.hash for m in marks] == [heads["clear"]]
    assert clear_marks(room.open_room()) == marks
    assert segments.current == 1
    got = {name: segments.of(head) for name, head in heads.items()}
    order = room.view().order
    # A concurrent head counts as having seen the Clear only if the replay ordered it later.
    seen = int(order.index(heads["clear"]) <= order.index(heads["concurrent"]))
    assert got == {
        "before": 0,
        "clear": 1,
        "after": 1,
        "concurrent": seen,
        "dropped-after": 1,
        "dropped-before": 0,
        "member-clear": 1,
    }
    assert segments.of("ab" * 32) == 0  # unknown head


def test_segments_agree_whatever_the_arrival_order():
    room, heads = forked_room()
    records = room.log.verified()
    parents = {r.hash: r.body["parent"] for r in records}
    marks, expected = room_segments(room.open_room())
    for seed in range(5):
        shuffled = random.Random(seed).sample(records, len(records))
        view = LogView(replay(shuffled, RoomRules(FAKE_HOOKS)), parents)
        segments = Segments(view, marks)
        assert [segments.of(h) for h in heads.values()] == [expected.of(h) for h in heads.values()]


class CountingOrder(tuple):
    """A replay order that counts how many of its entries are read."""

    read = 0

    def __iter__(self):
        for entry_hash in super().__iter__():
            self.read += 1
            yield entry_hash

    def __getitem__(self, key):
        got = super().__getitem__(key)
        self.read += len(got) if isinstance(key, slice) else 1
        return got

    def index(self, *args):
        at = super().index(*args)
        self.read += at + 1
        return at


def test_sorting_into_stretches_reads_the_order_once():
    order = CountingOrder(f"{i:064x}" for i in range(200))
    view = LogView(SimpleNamespace(states=dict.fromkeys(order), order=order, dropped={}), {})
    marks = [ClearMark(h, "aa" * 32, 1, 1) for h in tuple(order)[::4]]
    order.read = 0
    segments = Segments(view, marks)
    stretches = [segments.of(head) for head in tuple.__iter__(order)]
    assert stretches == [i // 4 + 1 for i in range(200)]
    assert order.read <= len(order)
