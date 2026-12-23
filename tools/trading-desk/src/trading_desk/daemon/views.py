"""api_handlers: what the daemon's local HTTP API (trading_desk.api) answers with.

`/status` is read from DaemonState and the config only (no broker call). `/books` does
a fresh read_book per book on the desk.db worker thread (the same read the timers do, so
it also refreshes order statuses and equity marks). Money goes out as decimal strings.
Error texts carry every configured secret masked; keys never appear in a reply. A position
with a stored thesis also carries its readable reasoning (D81), every text cleaned.
"""

import logging
import sqlite3
from decimal import Decimal
from typing import Any

from trading_desk.agents.context import OpenTradeLine
from trading_desk.agents.decider import REASONING_CAPS
from trading_desk.agents.reasoning import (
    REASONING_BY_DECIDER,
    REASONING_BY_SUMMARY,
    TradeReasoning,
    read_reasoning,
)
from trading_desk.api import ApiHandlers
from trading_desk.broker import symbol_key
from trading_desk.config import mask_secrets
from trading_desk.daemon.cycles import BookView, Desk, read_book
from trading_desk.notify import clean_text, reason_line

logger = logging.getLogger(__name__)

PERCENT_PLACES = Decimal("0.01")
RATIONALE_CHARS = 1500
PRICED_IN_CHARS = 800
REVIEW_NOTE_CHARS = 300
HORIZON_CHARS = 60


def api_handlers(desk: Desk) -> ApiHandlers:
    """The API's handlers, bound to the running desk."""

    async def books() -> dict[str, Any]:
        return {"books": [await _book_view(desk, name) for name in desk.brokers]}

    return ApiHandlers(
        status=lambda: status_view(desk),
        books=books,
        set_paused=desk.state.set_paused,
    )


def status_view(desk: Desk) -> dict[str, Any]:
    """The /status reply: daemon up, usage-out, stale sources, one line per book."""
    return {
        "daemon": "up",
        "usage_out": desk.state.is_usage_out,
        "stale_sources": list(desk.state.stale_sources),
        "books": [_status_line(desk, name) for name in desk.brokers],
    }


def _status_line(desk: Desk, name: str) -> dict[str, Any]:
    """One book's config labels and in-process status (last_error is already masked)."""
    book = next(b for b in desk.settings.books if b.name == name)
    status = desk.state.books[name]
    return {
        "name": name,
        "mode": book.mode.upper(),
        "preset": book.preset,
        "paused": status.is_paused,
        "halted": status.is_halted,
        "last_cycle": status.last_cycle.isoformat() if status.last_cycle else None,
        "last_trigger": status.last_trigger,
        "last_error": status.last_error,
    }


async def _book_view(desk: Desk, name: str) -> dict[str, Any]:
    """One book's status line plus a fresh account read; a failed read gives "error"."""
    line = _status_line(desk, name)
    broker, book_id = desk.brokers[name], desk.book_ids[name]
    try:
        view: BookView = await desk.offload(lambda: read_book(broker, book_id, desk.clock()))
    except Exception as error:  # noqa: BLE001 - one bad book must not fail the whole reply
        text = f"{type(error).__name__}: {error}"
        return {**line, "error": mask_secrets(text, desk.settings.secret_values())}
    reasons = await _reasoning_for(desk, broker, view)
    return {**line, **_account(view, reasons)}


async def _reasoning_for(desk: Desk, broker: Any, view: BookView) -> dict[int, TradeReasoning]:
    """The open trades' stored reasoning. Display only, so a failed read gives {} (the
    book's money must still show)."""
    trade_ids = [t.trade_id for t in view.open_trades]
    try:
        return await desk.offload(lambda: read_reasoning(broker.db, trade_ids))
    except sqlite3.Error:
        logger.exception("reading the open trades' reasoning failed")
        return {}


def _account(view: BookView, reasons: dict[int, TradeReasoning]) -> dict[str, Any]:
    """Equity, P&L vs the day-open mark, buying power and open positions."""
    state = view.account.state
    pnl = state.equity - state.day_open_equity
    pct = pnl / state.day_open_equity * 100 if state.day_open_equity else Decimal(0)
    return {
        "equity": str(state.equity),
        "day_open_equity": str(state.day_open_equity),
        "pnl": str(pnl),
        "pnl_pct": str(pct.quantize(PERCENT_PLACES)),
        "buying_power": str(state.buying_power),
        # BookState has no cash field; this is Alpaca's cash-only buying power.
        "non_marginable_buying_power": str(state.non_marginable_buying_power),
        "positions": [_position(p, view.open_trades, reasons) for p in view.account.positions],
    }


def _position(
    position: dict[str, Any],
    trades: tuple[OpenTradeLine, ...],
    reasons: dict[int, TradeReasoning],
) -> dict[str, Any]:
    """One Alpaca position with the desk's stop/target/usage-out from its open trade.

    Matched by symbol (crypto-safe); with several open trades on one symbol the first
    (oldest) one's thesis is shown. An adopted or hand-made position has None there, and
    no reasoning keys unless its trade has a theses row.
    """
    symbol = str(position.get("symbol", ""))
    trade = next((t for t in trades if symbol_key(t.symbol) == symbol_key(symbol)), None)
    reasoning = _reasoning(reasons[trade.trade_id]) if trade and trade.trade_id in reasons else {}
    return {
        "symbol": symbol,
        "side": position.get("side"),
        "qty": position.get("qty"),
        "entry": position.get("avg_entry_price"),
        "now": position.get("current_price"),
        "unrealized_pl": position.get("unrealized_pl"),
        "stop": _text(trade.stop) if trade else None,
        "target": _text(trade.target) if trade else None,
        "usage_out": trade.usage_out if trade else None,
        **reasoning,
    }


def _reasoning(r: TradeReasoning) -> dict[str, Any]:
    """One trade's readable reasoning for the console; every text is cleaned model text."""
    known_by = (REASONING_BY_DECIDER, REASONING_BY_SUMMARY)
    fields = {key: clean_text(getattr(r, key), cap) for key, cap in REASONING_CAPS.items()}
    return {
        "reason_line": reason_line(r.catalyst, r.why, r.rationale),
        **fields,
        "rationale": clean_text(r.rationale, RATIONALE_CHARS),
        "priced_in": clean_text(r.priced_in, PRICED_IN_CHARS),
        "review_note": clean_text(r.review_note, REVIEW_NOTE_CHARS),
        "reasoning_by": r.reasoning_by if r.reasoning_by in known_by else "",
        "horizon": clean_text(r.horizon, HORIZON_CHARS),
        "expected_gain_pct": float(r.expected_gain_pct),
        "probability": float(r.probability),
        "trade_source": r.source,
    }


def _text(value: Decimal | None) -> str | None:
    """A Decimal as a string, None kept."""
    return None if value is None else str(value)
