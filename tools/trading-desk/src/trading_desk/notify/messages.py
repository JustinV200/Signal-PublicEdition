"""Pure text formatters for the owner's texts (spec 7.12, 7.11, 7.17, 7.13).

Short, plain, no emoji. Money is Decimal; signed numbers carry an explicit +/- and a label so
nothing relies on colour. Callers pass plain values, never config or keys, so no secret can
leak into a text.
"""

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from trading_desk.guards import LimitTrip

CENT = Decimal("0.01")


def money(amount: Decimal) -> str:
    """Dollars to the cent: $1,234.50 (negative: -$4.00)."""
    cents = amount.quantize(CENT, rounding=ROUND_HALF_UP)
    sign = "-" if cents < 0 else ""
    return f"{sign}${abs(cents):,}"


def signed_money(amount: Decimal) -> str:
    """Like money, always with a sign: +$12.30, -$4.00, +$0.00 (zero after rounding is +)."""
    text = money(amount)
    return text if text.startswith("-") else "+" + text


@dataclass(frozen=True)
class Trade:
    """One trade to text about. status is "placed" or "filled"; size is e.g. "10 shares";
    price None means a market order not filled yet (texted "at market")."""

    book: str
    status: str
    side: str
    symbol: str
    size: str
    price: Decimal | None


def order_phrase(trade: Trade) -> str:
    """The order part of a trade's text: "BUY 10 shares XYZ at market"."""
    t = trade
    at = "market" if t.price is None else money(t.price)
    return f"{t.side.upper()} {t.size} {t.symbol} at {at}"


def trade_text(trade: Trade) -> str:
    """One trade as a short text."""
    return f"[{trade.book}] Trade {trade.status}: {order_phrase(trade)}."


def limit_trip_text(trip: LimitTrip) -> str:
    """One hard-limit trip (spec 7.17): which limit, which book; trip.message has the numbers."""
    return (
        f"[{trip.book}] Limit tripped: {trip.limit}. "
        f"{trip.message} New entries blocked; open positions keep their exits."
    )


def usage_out_text(book: str, symbol: str, action: str) -> str:
    """A usage-out action taken on one position (spec 7.11); action is e.g. "sell" or "hold"."""
    return f"[{book}] Usage out: {action} {symbol} done per stored plan."


def daily_summary_text(
    book: str, day: str, trades: int, pnl: Decimal, equity: Decimal, status: str = ""
) -> str:
    """End-of-day summary for one book; status (e.g. "halted", "paused") is shown when set."""
    tag = f" ({status})" if status else ""
    return (
        f"[{book}] Daily summary {day}{tag}: {trades} trades, P&L {signed_money(pnl)}, "
        f"equity {money(equity)}."
    )


def paper_day_text(book: str, trades: int, pnl: Decimal, errors: int) -> str:
    """The paper-day summary the go-live flow waits for (spec 7.13)."""
    return (
        f"[{book}] Paper day done: {trades} trades, P&L {signed_money(pnl)}, {errors} errors. "
        "Ready for you to review before going live."
    )


def paper_started_text(day: str, books: list[str], ends_at: datetime) -> str:
    """The paper run started: date, books running, end time."""
    return f"Paper run started {day}. Books: {', '.join(books)}. Ends {ends_at:%H:%M}."
