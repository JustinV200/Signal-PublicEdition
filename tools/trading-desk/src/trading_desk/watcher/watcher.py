"""Watcher: the market watcher's state (spec 7.4). Bars, trades, news and day stats come in;
a ranked watchlist, the symbols to stream and flags for triage come out.

It does no I/O. The stream runners and the news poller (feeds.py) call on_bar, on_trade and
on_news; the daemon sets held symbols, the watchlist and the reconcile watches and, on
its triage timer, calls on_day_stats; earnings flags come in through raise_flags;
agents add symbols for a while; triage drains the flags.
"""

from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal

from trading_desk.broker import Watch, symbol_key
from trading_desk.config import Signals, Stream
from trading_desk.watcher.day_moves import DayMoves
from trading_desk.watcher.day_stats import DayStats
from trading_desk.watcher.flags import Flag, FlagBuffer
from trading_desk.watcher.market import Bar, Trade, price_before
from trading_desk.watcher.news import NewsItem
from trading_desk.watcher.rules import level_flags, news_flags, signal_flags
from trading_desk.watcher.signals import SymbolSignals, compute_signals
from trading_desk.watcher.symbols import SymbolSet


class Watcher:
    """The code-tier market watcher.

    Args:
        stream: [stream] settings (stock symbol cap).
        signals: [signals] settings (windows and thresholds).
        clock: The current time (timezone-aware UTC).
    """

    def __init__(self, stream: Stream, signals: Signals, clock: Callable[[], datetime]) -> None:
        self._config = signals
        self._clock = clock
        self.flags = FlagBuffer(timedelta(seconds=signals.cooldown_seconds))
        self.stocks = SymbolSet(stream.max_symbols, score=self.score)
        # The crypto stream has no symbol cap that we know of (spikes.md section 7).
        self.crypto = SymbolSet(None, score=self.score)
        self._bars: dict[str, deque[Bar]] = {}
        # symbol_key -> (symbol as streamed, its latest signals).
        self._signals: dict[str, tuple[str, SymbolSignals]] = {}
        self._held: set[str] = set()
        self._watches: dict[str, Watch] = {}
        self._day_moves = DayMoves(signals)
        # Crypto pair's symbol_key -> its news proxy tickers ([stream] crypto_news_proxies).
        self._proxies = {
            symbol_key(pair): proxies for pair, proxies in stream.crypto_news_proxies.items()
        }

    def set_held(self, stocks: Iterable[str], crypto: Iterable[str]) -> None:
        """Replace the held symbols (pinned on their streams; crypto in "BTC/USD" form)."""
        stocks, crypto = list(stocks), list(crypto)
        self.stocks.set_held(stocks)
        self.crypto.set_held(crypto)
        self._held = {symbol_key(symbol) for symbol in stocks + crypto}

    def set_watchlist(self, stocks: Iterable[str], crypto: Iterable[str]) -> None:
        """Replace the watchlists, best first (the order breaks rank ties)."""
        self.stocks.set_watchlist(stocks)
        self.crypto.set_watchlist(crypto)

    def set_watches(self, watches: Iterable[Watch]) -> None:
        """Replace the code-watched positions (broker.reconcile's watches, then each new one)."""
        self._watches = {symbol_key(watch.symbol): watch for watch in watches}

    def add_symbol(self, symbol: str, until: datetime) -> str | None:
        """An agent's add: stream symbol until the given time. Crypto is "BASE/QUOTE".

        Returns:
            None when accepted, else the refusal reason (stream full of held/added symbols).
        """
        symbols = self.crypto if "/" in symbol else self.stocks
        return symbols.add(symbol, until, self._clock())

    def stock_symbols(self) -> tuple[str, ...]:
        """Symbols for the stock stream now."""
        self._prune()
        return self.stocks.active(self._clock())

    def crypto_symbols(self) -> tuple[str, ...]:
        """Symbols for the crypto stream now."""
        self._prune()
        return self.crypto.active(self._clock())

    def news_symbols(self) -> tuple[str, ...]:
        """Symbols the news poll covers: everything streamed (held symbols included), then
        the news proxies of the streamed crypto pairs."""
        streamed = self.stock_symbols() + self.crypto_symbols()
        proxies = [proxy for proxy in self._proxied() if proxy not in streamed]
        return streamed + tuple(proxies)

    def _proxied(self) -> dict[str, list[str]]:
        """News proxy ticker -> the streamed crypto pairs it stands in for (config order)."""
        proxied: dict[str, list[str]] = {}
        for pair in self.crypto_symbols():
            for proxy in self._proxies.get(symbol_key(pair), ()):
                proxied.setdefault(proxy, []).append(pair)
        return proxied

    def on_bar(self, bar: Bar) -> None:
        """Take a minute bar: update the symbol's window and signals, raise flags. A bar
        not newer than the window's last (a gap-fill repeat) is ignored."""
        key = symbol_key(bar.symbol)
        window = self._bars.setdefault(key, deque(maxlen=self._config.window_bars))
        if window and bar.at <= window[-1].at:
            return
        window.append(bar)
        closes = [item.close for item in window]
        signals = compute_signals(
            closes, [item.volume for item in window], self._config.momentum_bars
        )
        self._signals[key] = (bar.symbol, signals)
        self._push(signal_flags(bar.symbol, signals, self._config, key in self._held, bar.at))
        self._check_levels(bar.symbol, bar.close, bar.at)

    def on_trade(self, trade: Trade) -> None:
        """Take a trade print: check it against the position's stop and target."""
        self._check_levels(trade.symbol, trade.price, trade.at)

    def on_news(self, items: Iterable[NewsItem]) -> None:
        """Take new stories: flag those tagged with a held or streamed symbol, each with
        the price at publish time read from the bars (so the decider can see the move
        since; the window is still fresh now, but not by decision time). A story tagged with
        a crypto pair's news proxy flags the pair too; an unstreamed proxy gets no flag."""
        streamed = self.stock_symbols() + self.crypto_symbols()
        watched = {symbol_key(symbol): symbol for symbol in streamed}
        proxied = self._proxied()
        for item in items:
            flags = news_flags(item, self._held, watched, proxied)
            self._push([self._with_news_price(flag) for flag in flags])

    def on_day_stats(self, stats: Mapping[str, DayStats]) -> None:
        """Take day stats (symbol -> stats, fetched by the daemon): flag symbols that have
        moved a new step from their previous close (see day_moves.py)."""
        at = self._clock()
        for symbol, day in stats.items():
            flag = self._day_moves.check(symbol, day, symbol_key(symbol) in self._held, at)
            if flag is not None:
                self._push([flag])

    def raise_flags(self, flags: Iterable[Flag]) -> None:
        """Queue flags the daemon raised from other data (earnings); cooldowns apply."""
        self._push(list(flags))

    def _with_news_price(self, flag: Flag) -> Flag:
        """flag with news_price set from the symbol's bar window (None if it can't say)."""
        bars = self._bars.get(symbol_key(flag.symbol), ())
        return replace(flag, news_price=price_before(bars, flag.at))

    def score(self, symbol: str) -> float:
        """symbol's rank score (0 until it has bars)."""
        entry = self._signals.get(symbol_key(symbol))
        return entry[1].score if entry else 0.0

    def ranked(self) -> list[tuple[str, SymbolSignals]]:
        """Every streamed symbol with signals, best score first (the ranked watchlist, spec 7.6)."""
        self._prune()
        return sorted(self._signals.values(), key=lambda pair: -pair[1].score)

    def drain(self) -> tuple[Flag, ...]:
        """Take the queued flags for triage, highest priority first."""
        return self.flags.drain()

    def _prune(self) -> None:
        """Forget bars and signals of symbols no longer streamed, so ranked() has no stale
        movers and an evicted symbol can't swap back in on its old score."""
        now = self._clock()
        keep = {symbol_key(s) for s in self.stocks.active(now) + self.crypto.active(now)}
        self._bars = {key: bars for key, bars in self._bars.items() if key in keep}
        self._signals = {key: sig for key, sig in self._signals.items() if key in keep}

    def _check_levels(self, symbol: str, price: Decimal, at: datetime) -> None:
        """Raise near-stop / near-target flags if symbol is a code-watched position."""
        watch = self._watches.get(symbol_key(symbol))
        if watch is not None:
            self._push(level_flags(symbol, price, watch, self._config.near_level_pct, at))

    def _push(self, flags: list[Flag]) -> None:
        """Queue flags (the buffer drops cooldown repeats)."""
        for flag in flags:
            self.flags.push(flag)
