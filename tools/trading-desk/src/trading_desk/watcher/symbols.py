"""SymbolSet: which symbols one live stream carries, under its symbol cap (spec 7.4).

The set is worked out, not edited in place: held symbols first (pinned), then the agents'
unexpired adds, then watchlist symbols by rank until the cap. So an add "evicts" the
lowest-ranked watchlist symbol when the cap is full (held symbols are never evicted), and
once the add expires that symbol comes back on its own.
Symbols are compared through symbol_key, so "BTC/USD" and "BTCUSD" are one symbol.
"""

from collections.abc import Callable, Iterable
from datetime import datetime

from trading_desk.broker import symbol_key


def _no_score(_symbol: str) -> float:
    """Default ranking: every symbol equal, so the watchlist's own order decides."""
    return 0.0


class SymbolSet:
    """The symbols for one stream (stocks: capped at [stream] max_symbols; crypto: no cap).

    Args:
        max_symbols: Most symbols at once; None means no cap.
        score: A symbol's rank score, higher first (the watcher's signal score). Ties keep
            the watchlist's order.
    """

    def __init__(self, max_symbols: int | None, score: Callable[[str], float] = _no_score) -> None:
        self._max_symbols = max_symbols
        self._score = score
        # symbol_key -> the symbol as first given (the stream needs Alpaca's own form).
        self._held: dict[str, str] = {}
        self._watchlist: dict[str, str] = {}
        # symbol_key -> (symbol, end time) for agent adds.
        self._adds: dict[str, tuple[str, datetime]] = {}

    def set_held(self, symbols: Iterable[str]) -> None:
        """Replace the held symbols (pinned: never evicted)."""
        self._held = _keyed(symbols)

    def set_watchlist(self, symbols: Iterable[str]) -> None:
        """Replace the watchlist, in tie-break order (best first)."""
        self._watchlist = _keyed(symbols)

    def add(self, symbol: str, until: datetime, now: datetime) -> str | None:
        """Stream symbol until the given time (an agent's add); it reverts on its own after.

        Re-adding a symbol keeps the later end time; adding a held symbol changes nothing.

        Args:
            symbol: The symbol in Alpaca's form.
            until: When the add expires (timezone-aware).
            now: The current time.

        Returns:
            None when accepted, else why it was refused (the stream is full of held symbols
            and unexpired adds, or the end time has passed).
        """
        key = symbol_key(symbol)
        if until <= now:
            return f"end time {until.isoformat()} is not in the future"
        self._drop_expired(now)
        if key in self._held:
            return None
        if key in self._adds:
            self._adds[key] = (self._adds[key][0], max(until, self._adds[key][1]))
            return None
        if self._max_symbols is not None and len(self._held) + len(self._adds) >= self._max_symbols:
            return f"stream full: all {self._max_symbols} slots are held symbols or agent adds"
        self._adds[key] = (symbol, until)
        return None

    def active(self, now: datetime) -> tuple[str, ...]:
        """The symbols to stream now: held, then unexpired adds, then the best-ranked
        watchlist symbols, up to the cap."""
        self._drop_expired(now)
        chosen = dict(self._held)
        for key, (symbol, _until) in self._adds.items():
            chosen.setdefault(key, symbol)
        order = {key: index for index, key in enumerate(self._watchlist)}
        ranked = sorted(
            (key for key in self._watchlist if key not in chosen),
            key=lambda key: (-self._score(self._watchlist[key]), order[key]),
        )
        for key in ranked:
            chosen[key] = self._watchlist[key]
        symbols = tuple(chosen.values())
        # TODO: held symbols past the cap (over 30 positions) are cut here, so they go
        # unwatched; poll their prices over REST if a book ever holds that many.
        return symbols if self._max_symbols is None else symbols[: self._max_symbols]

    def _drop_expired(self, now: datetime) -> None:
        """Forget adds whose end time has passed."""
        self._adds = {key: add for key, add in self._adds.items() if add[1] > now}


def _keyed(symbols: Iterable[str]) -> dict[str, str]:
    """symbols by symbol_key, first spelling kept, order kept."""
    keyed: dict[str, str] = {}
    for symbol in symbols:
        keyed.setdefault(symbol_key(symbol), symbol)
    return keyed
