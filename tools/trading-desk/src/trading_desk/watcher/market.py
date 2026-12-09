"""Market events the watcher consumes: minute bars and trades, prices as exact Decimal.

Both the live stream (stream/protocol.py) and the REST gap-fill (stream/history.py) turn
Alpaca's data into these, so the signal and flag code never sees a wire format. Also
price_before, the price at a past moment read back from a bar window.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

BAR_LENGTH = timedelta(minutes=1)
# A bar that ended longer than this before the moment asked about is too old to stand
# for the price then (a stream outage or the overnight gap): the price is unknown.
MAX_PRICE_GAP = timedelta(minutes=5)


@dataclass(frozen=True)
class Bar:
    """One minute bar.

    Attributes:
        symbol: As Alpaca sends it ("AAPL", "BTC/USD").
        at: Bar start time (timezone-aware UTC).
        open, high, low, close: Prices.
        volume: Shares or coins traded (fractional for crypto).
    """

    symbol: str
    at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal


@dataclass(frozen=True)
class Trade:
    """One trade print.

    Attributes:
        symbol: As Alpaca sends it.
        at: Trade time (timezone-aware UTC).
        price: Trade price.
    """

    symbol: str
    at: datetime
    price: Decimal


def price_before(bars: Iterable[Bar], when: datetime) -> Decimal | None:
    """The price at or just before `when`, from minute bars (oldest first).

    The close of the last bar that ended by `when`, or the open of the bar `when` falls
    inside; None when no bar starts by `when` or the last one ended over MAX_PRICE_GAP
    before it.
    """
    for bar in reversed(list(bars)):
        if bar.at > when:
            continue
        ended = bar.at + BAR_LENGTH
        if when < ended:
            return bar.open
        return bar.close if when - ended <= MAX_PRICE_GAP else None
    return None
