"""The order rule: false times can't bury honest lines, and shown lines stay where they are."""

from collections import Counter

import pytest
from chat.order.installs import DAY, HOUR, LIE, Y2K, Pc, T, line
from chat.order.random_room import Room

SEEDS = 10


@pytest.mark.parametrize("lies", [50, 200])
def test_future_lines_never_bury_new_ones(lies):
    pc = Pc()
    pc.see(T, *[line("M", i, LIE) for i in range(lies)])
    for i in range(300):
        order = pc.see(T + 1 + i, line("ab"[i % 2], i, T + 1 + i))
    assert all(h[0] != "M" for h in order[-lies:])


def test_random_rooms():
    checks = Counter()
    for seed in range(SEEDS):
        Room(seed, checks).run()
    # Without this an order that leaves the false lines last would skip every check and pass.
    assert checks["ran"] >= 0.9 * checks["due"] > 0, checks


def _kept(before, after):
    """Whether the lines shown `before` are still in that order."""
    old = set(before)
    return [h for h in after if h in old] == before


def _later_liar_line():
    pc = Pc()
    before = pc.see(T, line("A", 1, T), line("M", 1, LIE))
    assert _kept(before, pc.see(T + 2 * HOUR, line("M", 2, 0)))


def _fast_member_then_year_2000():
    pc = Pc()
    pc.see(T - DAY, line("C", 1, T - DAY))
    for i in range(20):
        pc.see(T + i * 600, line("A", i, T + i * 600))
        pc.see(T + i * 600 + 90, line("C", i + 2, T + i * 600 + 210))
    before = pc.see(T + 12000)
    assert _kept(before, pc.see(T + 12000, line("C", 99, Y2K)))


def _late_joiner_then_set_back():
    pc, now = Pc(), T + 3 * DAY
    false = line("C", 1, T + 5 * DAY)
    a = [line("A", i, T + i * HOUR + 60) for i in range(2, 12)]
    c = [line("C", i, T + i * HOUR) for i in range(2, 12)]
    pc.see(now, false)
    pc.see(now + 5, *a)
    before = pc.see(now + 20, *c)
    # The false line goes up to C2's time, not to the bottom, in batches or in one read.
    for order in (before, Pc().see(now, false, *a, *c)):
        assert order[:3] == ["C1", "C2", "A2"] and order[-1] == "A11"
    assert pc.see(Y2K) == before
    assert pc.see(now + HOUR) == before


def _history_through_a_set_back():
    pc = Pc()
    before = pc.see(T, *[line("A", i, T - 4 * HOUR + i) for i in range(100)])
    assert pc.see(T - 3 * HOUR) == before
    assert pc.see(T - 3 * HOUR + 5, line("me", 1, T - 3 * HOUR + 5))[-1] == "me1"
    assert pc.see(T + 9, line("A", 100, T + 9))[-1] == "A100"


@pytest.mark.parametrize(
    "case",
    [
        _later_liar_line,
        _fast_member_then_year_2000,
        _late_joiner_then_set_back,
        _history_through_a_set_back,
    ],
)
def test_shown_lines_stay_put(case):
    case()
