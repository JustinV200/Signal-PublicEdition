"""The daemon's periodic book upkeep: holdings, code watches and exits.

`refresh_books` (every maintenance tick and at start): per book a fresh read (which also
stores equity marks and the halted flag), broker.reconcile (adopts orphans, re-arms code
watches), exit follow-ups and a text for option watches nothing prices; then the watcher
gets the held symbols and every watch (its [stream] watchlists, set at start, stay).
`check_exits` (every few seconds): fire crossed code exits from the streamed prices.
`rebalance_cores` (maintenance ticks in regular hours): each book's core, once per ET day.
"""

import logging
from datetime import date
from typing import Any

from trading_desk.books import trading_day, watch_asset_classes
from trading_desk.broker import LegOutcome, Proposal, Watch, reconcile
from trading_desk.config import CRYPTO_SEPARATOR
from trading_desk.daemon.cycles.book_view import read_book
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.exits import Notice
from trading_desk.rebalance import rebalance_core

logger = logging.getLogger(__name__)

CRYPTO = "crypto"
# Quote currencies of Alpaca crypto pairs, longest first so "USDT" isn't read as "USD".
CRYPTO_QUOTES = ("USDT", "USDC", "USD", "BTC")


async def refresh_books(desk: Desk) -> None:
    """Refresh every book's holdings, watches and in-flight exits; feed the watcher.

    A book that fails (any error) keeps its last held symbols and watches (so nothing is
    unpinned from the streams) and records the error on its status; the others go on.

    TODO: the big-win text (spec 7.12, M3): when a book's equity passes its
    big_win_next_cents mark, text it once and raise the mark; check it here per book.
    """
    for book in desk.brokers:
        try:
            symbols, watches, is_halted, notices = await desk.offload(
                lambda b=book: _refresh_book(desk, b)
            )
        except Exception as error:  # noqa: BLE001 - one bad book must not stop the others
            logger.exception("refreshing %s failed", book)
            desk.record_error(book, f"refresh: {type(error).__name__}: {error}")
            continue
        desk.holdings[book] = (symbols, watches)
        desk.state.books[book].is_halted = is_halted
        await _send_notices(desk, notices)
    held = [s for symbols, _ in desk.holdings.values() for s in symbols]
    desk.held = tuple(dict.fromkeys(held))
    crypto = [symbol for symbol in desk.held if CRYPTO_SEPARATOR in symbol]
    stocks = [symbol for symbol in desk.held if CRYPTO_SEPARATOR not in symbol]
    desk.watcher.set_held(stocks, crypto)
    desk.watcher.set_watches(w for _, watches in desk.holdings.values() for w in watches)


async def check_exits(desk: Desk) -> None:
    """Fire every book's crossed code exits at the latest streamed prices.

    A book whose check fails is logged with the error on its status; the others still run.
    """
    prices = dict(desk.prices)
    for book, broker in desk.brokers.items():
        tracker, ledger_for = desk.exits[book], desk.ledger_for(book)
        try:
            notices = await desk.offload(
                lambda t=tracker, b=broker, f=ledger_for: t.check(b, prices, f)
            )
        except Exception as error:  # noqa: BLE001 - one book must not stop the others' exits
            logger.exception("exit check for %s failed", book)
            desk.record_error(book, f"exits: {type(error).__name__}: {error}")
            continue
        await _send_notices(desk, notices)


async def rebalance_cores(desk: Desk) -> None:
    """Rebalance each book's core once per ET day. The caller runs it only in regular hours.

    Skipped for a paused book (tried again next tick) and for a book with no core. A
    halted book or one past a hard limit still runs: the guards refuse its buys like any
    new entry, while trims (closing orders) still go. Usage-out doesn't stop it (no
    model call). Targets come from the loaded config each run. A failure is logged and
    kept on the book's status and the day isn't marked done, so the next tick retries; a
    retry the same day resumes orders already sent (the day is in their proposal_id),
    never doubling them. Orders tried go in the decision log under call "core"; each one
    sent is texted.
    """
    day = trading_day(desk.clock())
    for book, broker in desk.brokers.items():
        if desk.core_days.get(book) == day or desk.state.books[book].is_paused:
            continue
        ledger_for = desk.ledger_for(book)
        try:
            results = await desk.offload(lambda b=broker, f=ledger_for: rebalance_core(b, f, day))
        except Exception as error:  # noqa: BLE001 - one book's core must not stop the rest
            logger.exception("core rebalance for %s failed", book)
            desk.record_error(book, f"core: {type(error).__name__}: {error}")
            continue
        desk.core_days[book] = day
        await _report_core(desk, book, day, results)


async def _report_core(
    desk: Desk, book: str, day: date, results: tuple[tuple[Proposal, tuple[LegOutcome, ...]], ...]
) -> None:
    """Decision-log every core order tried and text each one sent once (a same-day retry
    resumes orders already sent and texted; shortcut: after a restart that day a resumed
    order is texted again, since sent texts live in memory)."""
    orders = [
        {
            "proposal_id": p.proposal_id,
            "symbol": p.symbol,
            "side": p.side,
            "qty": format(p.qty, "f") if p.qty else None,
            "notional": format(p.notional, "f") if p.notional else None,
            "status": (o.order or {}).get("status", "not_sent"),
            "reasons": [r.message for r in o.decision.reasons] if o.decision else [],
            "error": o.error,
        }
        for p, outcomes in results
        for o in outcomes
    ]
    if orders:
        desk.log.log_orders("core", f"core-{book}-{day}", orders)
    for order in orders:
        if order["status"] != "not_sent":
            size = f"${order['notional']}" if order["notional"] else f"{order['qty']} sh"
            text = f"{book} core: {order['side']} {size} {order['symbol']}"
            await desk.text_once(("core", book, order["proposal_id"]), text)


def stream_symbol(position: dict[str, Any]) -> str:
    """A position's symbol as the streams want it: crypto as "BASE/QUOTE" (Alpaca's
    positions may say "BTCUSD"; watcher README)."""
    symbol = str(position.get("symbol", ""))
    if position.get("asset_class") != CRYPTO or "/" in symbol:
        return symbol
    for quote in CRYPTO_QUOTES:
        if symbol.endswith(quote) and len(symbol) > len(quote):
            return f"{symbol[: -len(quote)]}/{quote}"
    return symbol


def _refresh_book(
    desk: Desk, book: str
) -> tuple[tuple[str, ...], tuple[Watch, ...], bool, list[Notice]]:
    """Worker thread: read the book, reconcile, re-arm its exits and follow them up.
    Returns (held symbols as streamed, its code watches, halted flag, texts)."""
    broker, book_id = desk.brokers[book], desk.book_ids[book]
    view = read_book(broker, book_id, desk.clock())
    report = reconcile(broker)
    tracker = desk.exits[book]
    tracker.arm(report.watches)
    classes = watch_asset_classes(broker.db, report.watches)
    notices = tracker.unpriced_options(classes) + tracker.follow_up(broker, desk.ledger_for(book))
    symbols = tuple(stream_symbol(p) for p in view.account.positions)
    return symbols, report.watches, view.account.state.halted, notices


async def _send_notices(desk: Desk, notices: list[Notice]) -> None:
    """Text each notice once."""
    for notice in notices:
        await desk.text_once(notice.key, notice.text)
