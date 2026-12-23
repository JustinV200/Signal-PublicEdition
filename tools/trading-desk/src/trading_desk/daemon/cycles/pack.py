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

Earnings (Finnhub, cycles/earnings.py): held and flagged stocks' report dates and recent
quarters, plus watchlist stocks reporting soon.

Idle cash (premarket only): when the active sleeve (book value less the core reserve, per
core symbol the larger of target and market value, as broker.snapshot counts it) has had
under IDLE_INVESTED_SHARE in positions for IDLE_NUDGE_DAYS trading days in a row
(books.idle_days, closed-market days from the market calendar skipped), the pack carries
an IdleCash note.

Research: today's brief rides in every pack, with the morning's held-position reviews cut
to the book's own sleeve positions.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

from trading_desk.agents.context import (
    TRIGGER_PREMARKET,
    BookNumbers,
    ContextPack,
    CoreLine,
    FlagLine,
    IdleCash,
    PositionLine,
    PriceSummary,
    ResearchBrief,
    WatchEntry,
    news_facts,
)
from trading_desk.books import MARKET_TZ, idle_days
from trading_desk.broker import decimal_field, signed_qty, symbol_key
from trading_desk.config import Book
from trading_desk.daemon.cycles.book_view import BookView
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.earnings import pack_earnings
from trading_desk.daemon.cycles.research import todays_brief
from trading_desk.daemon.market_calendar import session_on
from trading_desk.guards import pot_cap
from trading_desk.watcher import DayStats, Flag

logger = logging.getLogger(__name__)

TRIAGE_NOTE = "triage_note"
TRIAGE_NOTE_DETAIL = "why Haiku triage escalated (model-written)"
STOCK_STREAM = "stocks_stream"
CRYPTO_STREAM = "crypto_stream"
# Ranked watchlist entries passed to the decider (best first); keeps the pack small.
WATCHLIST_LIMIT = 15
# The active sleeve is idle while under this share of it is in positions; the premarket
# pack nudges after this many idle trading days in a row.
IDLE_INVESTED_SHARE = Decimal("0.25")
IDLE_NUDGE_DAYS = 3
PERCENT = 100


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
    watchlist = _watchlist(desk)
    focus = [p.symbol for p in positions] + [flag.symbol for flag in request.flags]
    sleeve = tuple(p for p in positions if symbol_key(p.symbol) not in core_keys)
    core = _core_lines(config, numbers.pot_cap, positions, core_keys)
    sleeve_value = numbers.pot_cap - _reserve(core)
    return ContextPack(
        book=book,
        preset=config.preset,
        mode=config.mode,
        numbers=numbers,
        # The core's positions are code's: shown only in the core section.
        positions=sleeve,
        open_trades=view.open_trades,
        core=core,
        watchlist=watchlist,
        flags=_flag_lines(request, {symbol_key(p.symbol): p for p in prices}, now),
        stale_sources=desk.state.stale_sources,
        trigger=request.trigger,
        now=now,
        prices=prices,
        todays_trades=view.todays_trades,
        research=_book_research(todays_brief(desk), sleeve),
        earnings=pack_earnings(desk, focus, [entry.symbol for entry in watchlist]),
        idle_cash=_idle_cash(desk, view, sleeve_value, sleeve, now.date())
        if request.trigger == TRIGGER_PREMARKET
        else None,
    )


def _reserve(core: tuple[CoreLine, ...]) -> Decimal:
    """The core reserve: per core line the larger of its target and its market value."""
    return sum((max(line.target_value, line.market_value) for line in core), Decimal(0))


def _idle_cash(
    desk: Desk,
    view: BookView,
    sleeve_value: Decimal,
    sleeve: tuple[PositionLine, ...],
    today: date,
) -> IdleCash | None:
    """_idle_note, or None (logged) if it fails: the nudge is optional and run_decision
    has no guard around build_pack."""
    try:
        return _idle_note(desk, view, sleeve_value, sleeve, today)
    except Exception:  # noqa: BLE001 - an optional nudge must never stop a decision
        logger.exception("idle-cash note failed; deciding without it")
        return None


def _idle_note(
    desk: Desk,
    view: BookView,
    sleeve_value: Decimal,
    sleeve: tuple[PositionLine, ...],
    today: date,
) -> IdleCash | None:
    """The idle-cash note, or None unless the sleeve is idle now and was for
    IDLE_NUDGE_DAYS trading days before today (a sleeve with no value is never idle)."""
    if sleeve_value <= 0:
        return None
    invested = sum((abs(p.market_value) for p in sleeve), Decimal(0))
    floor = sleeve_value * IDLE_INVESTED_SHARE
    if invested >= floor:
        return None
    # desk.calendar reaches back past the look-back (market_calendar.PAST_DAYS); without
    # one (fetch failed) closed days fall back to weekends only.
    days = idle_days(
        view.sleeve_spans,
        view.first_day,
        today,
        floor,
        lambda day: session_on(day, desk.calendar) is not None,
    )
    if days < IDLE_NUDGE_DAYS:
        return None
    share = float(invested / sleeve_value * PERCENT)
    return IdleCash(round(sleeve_value - invested, 2), round(share, 1), days)


def _book_research(
    brief: ResearchBrief | None, positions: tuple[PositionLine, ...]
) -> ResearchBrief | None:
    """The day's brief with only the morning reviews of this book's own sleeve positions."""
    if brief is None:
        return None
    held = {symbol_key(p.symbol) for p in positions}
    reviews = tuple(r for r in brief.holdings if symbol_key(r.symbol) in held)
    return replace(brief, holdings=reviews)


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
