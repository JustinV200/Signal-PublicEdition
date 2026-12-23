"""BookView: one fresh read of a book (Alpaca account plus its open desk trades).

The read order is fixed (books README): refresh_order_statuses so filled entries stop
counting as pending, settle_trades so trades closed since the last read (and unfilled
entries) are closed with their realized P&L, then the ledger, the snapshot, and the
equity marks with the same `now`. Blocking: runs on the desk.db worker thread.

Trade times are stored as ISO UTC text and shown in market time (ET), so the decider can
tell today's trades (todays_trades) from positions carried over from earlier days. The
agent trades held in the last IDLE_LOOKBACK_DAYS ride along as spans for the premarket
idle-cash count (books.idle_days).
"""

import logging
import sqlite3
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from trading_desk.agents.context import DayTradeLine, OpenTradeLine
from trading_desk.books import (
    IDLE_LOOKBACK_DAYS,
    MARKET_TZ,
    SleeveSpan,
    build_ledger,
    day_start,
    first_mark_day,
    record_marks,
    settle_trades,
    sleeve_span,
)
from trading_desk.broker import (
    CORE_SOURCE,
    AccountSnapshot,
    BookBroker,
    managed_core,
    refresh_order_statuses,
    snapshot,
)

logger = logging.getLogger(__name__)

# A desk-placed trade's `opened` stays NULL; its entry order's first fill time stands in
# (not the submit time: a resting entry isn't a trade yet, a GTC entry can fill days after
# it was sent, and a resend rewrites submitted_at). NULL while nothing has filled.
OPENED = (
    "COALESCE(t.opened, (SELECT MIN(f.event_at) FROM order_fills f "
    "WHERE f.client_order_id = t.client_order_id AND f.is_leg = 0 AND f.filled_qty + 0 > 0))"
)
TRADES_FROM = "FROM trades t LEFT JOIN theses h ON h.trade_id = t.id "
# The core rebalancer's trades are code's, not the agents' (rebalance package).
NOT_CORE = f"t.source != '{CORE_SOURCE}'"
OPEN_TRADES_SQL = (
    f"SELECT t.id, t.symbol, t.side, t.qty, {OPENED} AS opened, h.stop, h.target, "
    f"h.usage_out_action, h.rationale {TRADES_FROM}"
    f"WHERE t.book_id = ? AND t.closed IS NULL AND {NOT_CORE} ORDER BY t.id"
)
# Stored times are UTC ISO text whose suffixes differ ('+00:00', or Alpaca's 'Z' with up
# to 9 fractional digits), but all share the 19-char YYYY-MM-DDTHH:MM:SS prefix and every
# suffix char (+ - . Z) sorts at or after '+', so a text compare against `since` orders
# correctly as long as `since` stays exactly that layout ('...T04:00:00+00:00').
# Entries with no fill have a NULL open time and no close, so they never match; entries
# that ended unfilled (unfilled = 1) aren't trades.
TODAYS_TRADES_SQL = (
    f"SELECT t.id, t.symbol, t.side, t.qty, {OPENED} AS opened, t.closed, t.entry, t.exit, "
    f"t.pnl_cents {TRADES_FROM}WHERE t.book_id = :book AND t.unfilled = 0 AND {NOT_CORE} "
    f"AND ({OPENED} >= :since OR t.closed >= :since) ORDER BY t.id"
)
# Agent trades held at any time since :since (filled entries only), for books.sleeve_span.
SLEEVE_SPANS_SQL = (
    f"SELECT {OPENED} AS opened, t.closed, t.qty, t.entry, t.instrument {TRADES_FROM}"
    f"WHERE t.book_id = :book AND t.unfilled = 0 AND {NOT_CORE} AND {OPENED} IS NOT NULL "
    "AND (t.closed IS NULL OR t.closed >= :since)"
)
CENTS = Decimal(100)


@dataclass(frozen=True)
class BookView:
    """A book as of one read.

    Attributes:
        account: Alpaca's account, positions and open orders, and the guards' BookState.
        open_trades: The desk's open trades with their theses (None fields when adopted).
        todays_trades: The desk's trades opened or closed on now's market day.
        core_symbols: symbol_keys code manages as core (broker.managed_core): their
            positions are the core's, not the agents'.
        sleeve_spans: Agent trades held in the last IDLE_LOOKBACK_DAYS, as held-day spans.
        first_day: The book's first day-open mark (when the desk started reading it).
    """

    account: AccountSnapshot
    open_trades: tuple[OpenTradeLine, ...]
    todays_trades: tuple[DayTradeLine, ...] = ()
    core_symbols: frozenset[str] = frozenset()
    sleeve_spans: tuple[SleeveSpan, ...] = ()
    first_day: date | None = None


def read_book(broker: BookBroker, book_id: int, now: datetime) -> BookView:
    """Refresh order statuses, settle trades, snapshot the account, store the equity marks.

    Raises:
        BrokerError: Alpaca couldn't be read (nothing is stored).
    """
    refresh_order_statuses(broker, book_id)
    try:
        settle_trades(broker.db, book_id, now)
    except Exception:
        # Scoring trades must never stop a cycle or code-exit arming: go on with the
        # stored values and retry on the next read.
        logger.exception("settling trades of book %s failed; using stored values", book_id)
    ledger = build_ledger(broker.db, book_id, now)
    account = snapshot(broker, ledger)
    record_marks(broker.db, book_id, account.state, now)
    rows = broker.db.execute(OPEN_TRADES_SQL, (book_id,)).fetchall()
    since = day_start(now).astimezone(UTC).isoformat()
    today = broker.db.execute(TODAYS_TRADES_SQL, {"book": book_id, "since": since}).fetchall()
    return BookView(
        account,
        tuple(_trade_line(row) for row in rows),
        tuple(_day_trade(row) for row in today),
        managed_core(broker.db, book_id, broker.book.core),
        *_idle_history(broker.db, book_id, now),
    )


def _idle_history(
    db: sqlite3.Connection, book_id: int, now: datetime
) -> tuple[tuple[SleeveSpan, ...], date | None]:
    """(sleeve spans, first mark day) for the idle count; ((), None) if a row is unreadable.
    Only the premarket nudge needs these, so a bad row must never stop the read (the
    maintenance tick, the API and the EOD summary share it)."""
    try:
        return _sleeve_spans(db, book_id, now), first_mark_day(db, book_id)
    except Exception:  # noqa: BLE001 - an optional nudge must never fail the read
        logger.exception("reading book %s's idle history failed; no idle-cash note", book_id)
        return (), None


def _sleeve_spans(db: sqlite3.Connection, book_id: int, now: datetime) -> tuple[SleeveSpan, ...]:
    """The agent trades held in the idle count's look-back window (unpriced ones left out).
    `since` keeps the layout TODAYS_TRADES_SQL's text compare needs."""
    since = day_start(now - timedelta(days=IDLE_LOOKBACK_DAYS)).astimezone(UTC).isoformat()
    rows = db.execute(SLEEVE_SPANS_SQL, {"book": book_id, "since": since}).fetchall()
    spans = (
        sleeve_span(r["opened"], r["closed"], r["qty"], r["entry"], r["instrument"]) for r in rows
    )
    return tuple(span for span in spans if span is not None)


def _trade_line(row: sqlite3.Row) -> OpenTradeLine:
    """One trades row (joined with its thesis) as the pack's line."""
    return OpenTradeLine(
        trade_id=row["id"],
        symbol=row["symbol"],
        side=row["side"],
        qty=row["qty"],
        opened=_market_time(row["opened"]),
        stop=_decimal(row["stop"]),
        target=_decimal(row["target"]),
        usage_out=row["usage_out_action"],
        rationale=row["rationale"],
    )


def _day_trade(row: sqlite3.Row) -> DayTradeLine:
    """One trades row opened or closed today as the pack's line."""
    pnl = row["pnl_cents"]
    return DayTradeLine(
        trade_id=row["id"],
        symbol=row["symbol"],
        side=row["side"],
        qty=row["qty"],
        opened=_market_time(row["opened"]),
        closed=_market_time(row["closed"]),
        entry=_decimal(row["entry"]),
        exit=_decimal(row["exit"]),
        pnl=None if pnl is None else Decimal(pnl) / CENTS,
    )


def _market_time(text: str | None) -> str | None:
    """A stored ISO UTC time as ISO market time (None stays None)."""
    if text is None:
        return None
    return datetime.fromisoformat(text).astimezone(MARKET_TZ).isoformat()


def _decimal(text: str | None) -> Decimal | None:
    """A TEXT decimal column; None when unset (no thesis, no fill yet; an adopted trade's
    entry may be "")."""
    return None if not text else Decimal(text)
