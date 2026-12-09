"""SymbolSet: the stream cap, pinned held symbols, eviction by rank, expiry and refusals."""

from datetime import UTC, datetime, timedelta

import pytest

from trading_desk.watcher import SymbolSet

T0 = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
SCORES = {"A": 1.0, "B": 3.0, "C": 2.0}


@pytest.mark.parametrize(
    ("cap", "held", "adds", "check_minutes", "expected", "refused"),
    [
        # An add takes a watchlist slot: the best-ranked watchlist symbol (B) keeps the last one.
        (3, ["H"], [("X", 10)], 0, ("H", "X", "B"), []),
        # Once the add expires, the evicted watchlist symbols come back by rank.
        (3, ["H"], [("X", 10)], 11, ("H", "B", "C"), []),
        # Everything pinned (held): the add is refused and nothing is evicted.
        (3, ["H1", "H2", "H3"], [("X", 10)], 0, ("H1", "H2", "H3"), ["X"]),
        # Unexpired adds count against the cap too; the third add has no room.
        (3, ["H"], [("X", 10), ("Y", 10), ("Z", 10)], 0, ("H", "X", "Y"), ["Z"]),
        # Crypto (no cap): "BTC/USD" is the held "BTCUSD", so the add changes nothing.
        (None, ["BTCUSD"], [("BTC/USD", 10)], 0, ("BTCUSD", "B", "C", "A"), []),
    ],
)
def test_active_symbols_respect_cap_pins_rank_and_expiry(
    cap: int | None,
    held: list[str],
    adds: list[tuple[str, int]],
    check_minutes: int,
    expected: tuple[str, ...],
    refused: list[str],
) -> None:
    symbols = SymbolSet(cap, score=lambda symbol: SCORES.get(symbol, 0.0))
    symbols.set_held(held)
    symbols.set_watchlist(["A", "B", "C"])
    refusals = [
        symbol
        for symbol, minutes in adds
        if symbols.add(symbol, T0 + timedelta(minutes=minutes), T0) is not None
    ]
    assert refusals == refused
    assert symbols.active(T0 + timedelta(minutes=check_minutes)) == expected
