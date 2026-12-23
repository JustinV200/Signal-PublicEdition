"""order_managers: pinned first in pin order, then latest interaction, then creation."""

from types import SimpleNamespace

import pytest

from claude_sessions.daemon.tree.order import order_managers


def agent(
    id: str,
    created: float,
    touched: float | None = None,
    pinned: float | None = None,
    replied: float | None = None,
):
    record = SimpleNamespace(
        id=id,
        created_at=created,
        last_interaction_at=touched,
        pinned_at=pinned,
        last_message_at=replied,
    )
    return SimpleNamespace(record=record)


CASES = {
    "recency_beats_creation": ([agent("a", 1, 50), agent("b", 2, 10)], ["a", "b"]),
    "untouched_falls_back_to_created": (
        [agent("a", 1), agent("b", 2), agent("c", 3, 2.5)],
        ["c", "b", "a"],
    ),
    "tie_newer_created_first": ([agent("a", 1, 9), agent("b", 2, 9)], ["b", "a"]),
    "newer_reply_beats_older_open": ([agent("a", 1, 10), agent("b", 2, replied=20)], ["b", "a"]),
    "older_reply_loses_to_newer_message_from_the_owner": (
        [agent("a", 1, 30, replied=5), agent("b", 2, 20, replied=10)],
        ["a", "b"],
    ),
    "reply_on_pinned_keeps_pin_order": (
        [agent("a", 1, pinned=10), agent("b", 2, pinned=20, replied=99), agent("c", 3, 50)],
        ["a", "b", "c"],
    ),
    "pinned_first_in_pin_order": (
        [agent("a", 1, 99), agent("b", 2, pinned=20), agent("c", 3, pinned=10)],
        ["c", "b", "a"],
    ),
    # A touched unpinned row never passes a pinned one, but orders by recency among the rest.
    "unpinned_stays_below_pinned_and_sorts_by_recency": (
        [agent("a", 1, 5), agent("b", 2, 99), agent("c", 3, 9), agent("d", 4, 1, pinned=7)],
        ["d", "b", "c", "a"],
    ),
}


@pytest.mark.parametrize(("sessions", "expected"), CASES.values(), ids=CASES.keys())
def test_order_managers(sessions, expected) -> None:
    assert [s.record.id for s in order_managers(sessions)] == expected
