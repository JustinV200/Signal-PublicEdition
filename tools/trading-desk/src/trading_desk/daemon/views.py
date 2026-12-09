"""api_handlers: what the daemon's local HTTP API (trading_desk.api) answers with.

`/status` is read from DaemonState and the config only (no broker call). `/books` does
a fresh read_book per book on the desk.db worker thread (the same read the timers do, so
it also refreshes order statuses and equity marks). Money goes out as decimal strings.
Error texts carry every configured secret masked; keys never appear in a reply.
"""

from decimal import Decimal
from typing import Any

from trading_desk.agents.context import OpenTradeLine
from trading_desk.api import ApiHandlers
from trading_desk.broker import symbol_key
from trading_desk.config import mask_secrets
from trading_desk.daemon.cycles import BookView, Desk, read_book

PERCENT_PLACES = Decimal("0.01")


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
    return {**line, **_account(view)}


def _account(view: BookView) -> dict[str, Any]:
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
        "positions": [_position(p, view.open_trades) for p in view.account.positions],
    }


def _position(position: dict[str, Any], trades: tuple[OpenTradeLine, ...]) -> dict[str, Any]:
    """One Alpaca position with the desk's stop/target/usage-out from its open trade.

    Matched by symbol (crypto-safe); with several open trades on one symbol the first
    (oldest) one's thesis is shown. An adopted or hand-made position has None there.
    """
    symbol = str(position.get("symbol", ""))
    trade = next((t for t in trades if symbol_key(t.symbol) == symbol_key(symbol)), None)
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
    }


def _text(value: Decimal | None) -> str | None:
    """A Decimal as a string, None kept."""
    return None if value is None else str(value)
