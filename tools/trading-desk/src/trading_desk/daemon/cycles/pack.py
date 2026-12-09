"""build_pack: fill the decider's ContextPack for one book from the daemon's live values.

Maps the watcher's flags, ranked watchlist and prices and the book's fresh read into the
context package's own plain types (it imports neither the watcher nor the broker). Triage
reasons are model text written after reading untrusted headlines (triage README), so they
ride in the pack's flags section as `triage_note` lines with the reason in `headline`:
render_pack frames that whole section with frame_untrusted before Opus sees it.

Price facts (spec 7.9, "priced in"): each flagged symbol gets a day summary from the
request's day stats (one Alpaca snapshot fetch per escalation, shared by every book), with
the last price from the live stream when there is one; each news flag gets its age and
the move since publish (the watcher's price at publish) and since the previous close.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal

from trading_desk.agents.context import (
    BookNumbers,
    ContextPack,
    CoreLine,
    FlagLine,
    PositionLine,
    PriceSummary,
    WatchEntry,
    news_facts,
)
from trading_desk.books import MARKET_TZ
from trading_desk.broker import decimal_field, signed_qty, symbol_key
from trading_desk.config import Book
from trading_desk.daemon.cycles.book_view import BookView
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.research import todays_brief
from trading_desk.guards import pot_cap
from trading_desk.watcher import DayStats, Flag

TRIAGE_NOTE = "triage_note"
TRIAGE_NOTE_DETAIL = "why Haiku triage escalated (model-written)"
STOCK_STREAM = "stocks_stream"
CRYPTO_STREAM = "crypto_stream"
# Ranked watchlist entries passed to the decider (best first); keeps the pack small.
WATCHLIST_LIMIT = 15


@dataclass(frozen=True)
class CycleRequest:
    """Why a decision cycle runs.

    Attributes:
        trigger: One of agents.context.TRIGGERS.
        flags: The watcher flags behind an escalation (empty for scheduled runs).
        notes: Triage's reasons (model-written, untrusted).
        day_stats: The flagged symbols' day stats, fetched once for every book's cycle
            (symbol as flagged -> stats; a symbol left out is unknown).
    """

    trigger: str
    flags: tuple[Flag, ...] = ()
    notes: tuple[str, ...] = ()
    day_stats: Mapping[str, DayStats] = field(default_factory=dict)


def build_pack(desk: Desk, book: str, view: BookView, request: CycleRequest) -> ContextPack:
    """The book's context pack for one decision.

    Raises:
        BrokerError: A position lacks a field (Alpaca sent something unexpected).
    """
    config = next(b for b in desk.settings.books if b.name == book)
    state = view.account.state
    numbers = BookNumbers(
        # shortcut: BookState has no cash field, and Alpaca's non-marginable buying power is
        # the cash an order can use; read the account's cash if the decider needs it exact.
        cash=state.non_marginable_buying_power,
        equity=state.equity,
        buying_power_left=pot_cap(state),
        pot_cap=state.pot + state.realized_pnl - state.set_aside,
        set_aside=state.set_aside,
    )
    # Market time, so the pack's date is the trading day its todays_trades belong to.
    now = desk.clock().astimezone(MARKET_TZ)
    prices = _price_summaries(desk, request)
    # Code-managed core symbols (a configured one with an open agent trade isn't core yet:
    # its position stays listed; one dropped from the config stays core until sold).
    core_keys = view.core_symbols
    positions = tuple(_position(p) for p in view.account.positions)
    return ContextPack(
        book=book,
        preset=config.preset,
        mode=config.mode,
        numbers=numbers,
        # The core's positions are code's: shown only in the core section.
        positions=tuple(p for p in positions if symbol_key(p.symbol) not in core_keys),
        open_trades=view.open_trades,
        core=_core_lines(config, numbers.pot_cap, positions, core_keys),
        watchlist=_watchlist(desk),
        flags=_flag_lines(request, {symbol_key(p.symbol): p for p in prices}, now),
        stale_sources=desk.state.stale_sources,
        trigger=request.trigger,
        now=now,
        prices=prices,
        todays_trades=view.todays_trades,
        research=todays_brief(desk),
    )


def _core_lines(
    config: Book, book_value: Decimal, positions: tuple[PositionLine, ...], held: frozenset[str]
) -> tuple[CoreLine, ...]:
    """The book's core holdings: target (book value x weight) and the market value the
    core holds now (0 for a symbol that isn't core yet: its position is an agent's), then
    any held core symbol dropped from the config (target 0: code is selling it)."""
    values = {
        symbol_key(p.symbol): p.market_value for p in positions if symbol_key(p.symbol) in held
    }
    configured = config.core_targets(book_value)
    lines = [
        CoreLine(symbol, config.core[symbol], target, values.get(symbol_key(symbol), Decimal(0)))
        for symbol, target in configured.items()
    ]
    known = {symbol_key(symbol) for symbol in configured}
    dropped = [p for p in positions if symbol_key(p.symbol) in held - known]
    return tuple(lines + [CoreLine(p.symbol, 0.0, Decimal(0), p.market_value) for p in dropped])


def _position(position: dict) -> PositionLine:
    """One Alpaca position JSON as a pack line (exact decimals)."""
    return PositionLine(
        symbol=str(position.get("symbol", "")),
        qty=signed_qty(position),
        avg_entry=decimal_field(position, "avg_entry_price"),
        market_value=decimal_field(position, "market_value"),
    )


def _watchlist(desk: Desk) -> tuple[WatchEntry, ...]:
    """The watcher's ranked symbols, then streamed symbols with no bars yet (score 0, e.g.
    the [stream] watchlists before the open), each with its last streamed price."""
    prices = {symbol_key(symbol): price for symbol, price in desk.prices.items()}
    scores = {symbol: signals.score for symbol, signals in desk.watcher.ranked()}
    streamed = desk.watcher.stock_symbols() + desk.watcher.crypto_symbols()
    seen = {symbol_key(symbol) for symbol in scores}
    unranked = [(symbol, 0.0) for symbol in streamed if symbol_key(symbol) not in seen]
    ranked = list(scores.items()) + unranked
    return tuple(
        WatchEntry(symbol, score, prices.get(symbol_key(symbol)))
        for symbol, score in ranked[:WATCHLIST_LIMIT]
    )


def _price_summaries(desk: Desk, request: CycleRequest) -> tuple[PriceSummary, ...]:
    """One day summary per flagged symbol (first flag's spelling). Last price: the stream's
    if it has one, else the snapshot's; while that stream is stale (down), the snapshot's
    first, since the stream's last print may be old."""
    streamed = {symbol_key(symbol): price for symbol, price in desk.prices.items()}
    stats = {symbol_key(symbol): day for symbol, day in request.day_stats.items()}
    stale = desk.state.stale_sources
    summaries: dict[str, PriceSummary] = {}
    for flag in request.flags:
        key = symbol_key(flag.symbol)
        if key in summaries:
            continue
        day = stats.get(key) or DayStats(None, None, None, None, None)
        # Stream names as MarketFeeds.stale_sources reports them; crypto is "BASE/QUOTE".
        stream = CRYPTO_STREAM if "/" in flag.symbol else STOCK_STREAM
        live = streamed.get(key)
        last = (day.last or live) if stream in stale else (live or day.last)
        summaries[key] = PriceSummary(
            flag.symbol, day.prev_close, day.open, day.high, day.low, last
        )
    return tuple(summaries.values())


def _flag_lines(
    request: CycleRequest, prices: Mapping[str, PriceSummary], now: datetime
) -> tuple[FlagLine, ...]:
    """The flags (headline and code-computed news facts for news hits), then triage's
    reasons as notes. prices: symbol_key -> the symbol's summary."""
    flags = [
        FlagLine(
            f.symbol,
            f.kind,
            f.detail,
            f.priority,
            f.news.headline if f.news else None,
            news_facts(f.at, now, f.news_price, prices[symbol_key(f.symbol)]) if f.news else None,
        )
        for f in request.flags
    ]
    notes = [FlagLine("", TRIAGE_NOTE, TRIAGE_NOTE_DETAIL, 0, note) for note in request.notes]
    return tuple(flags + notes)
