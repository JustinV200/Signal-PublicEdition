"""PricedWatcher: the market watcher, also keeping each symbol's latest streamed price.

Code exits (cycles/exits.py) need the latest price per symbol; the Watcher keeps bars for
signals but no last price, so this subclass records it on every trade print and bar
before handing the event on. build_feeds wires its on_bar/on_trade to the streams.
"""

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

from trading_desk.config import Signals, Stream
from trading_desk.watcher import Bar, Trade, Watcher


class PricedWatcher(Watcher):
    """A Watcher with `last_prices`: symbol (as streamed) -> latest trade or bar close.

    Args:
        stream, signals, clock: As Watcher.
    """

    def __init__(self, stream: Stream, signals: Signals, clock: Callable[[], datetime]) -> None:
        super().__init__(stream, signals, clock)
        self.last_prices: dict[str, Decimal] = {}

    def on_bar(self, bar: Bar) -> None:
        """Record the bar's close, then the Watcher's signals and flags."""
        self.last_prices[bar.symbol] = bar.close
        super().on_bar(bar)

    def on_trade(self, trade: Trade) -> None:
        """Record the print's price, then the Watcher's stop/target flags."""
        self.last_prices[trade.symbol] = trade.price
        super().on_trade(trade)
