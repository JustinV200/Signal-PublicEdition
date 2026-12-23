"""The daemon's side of company earnings (trading_desk.fundamentals): fetch, flag, block.

`refresh_earnings` runs on the fundamentals timer (loops.py, trading days only). When a
fetch slot is due it fetches the stock watchlist, held, streamed and research-idea stocks
from Finnhub on a thread (paced calls, up to ~2 per symbol), stores the round in desk.db
and raises earnings_reported flags; every tick it raises earnings_soon for held stocks
reporting soon (once per symbol per day). A refused key turns the feature off until a
restart; a rate limit, a network error or timeout, or a round where every call failed,
waits RETRY_AFTER. Nothing here ever stops the desk: errors are logged and the desk
decides without earnings.

`earnings_soon_symbols` is what the entry block in agents.execution reads, and
`pack_earnings` the context pack's earnings lines.
"""

import asyncio
import logging
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from trading_desk.agents.context import EarningsLine
from trading_desk.books import MARKET_TZ, trading_day
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.fundamentals import (
    MORNING,
    EarningsState,
    FinnhubAuthError,
    FinnhubRateLimited,
    FinnhubUnreachable,
    due_slot,
    earnings_lines,
    fetch_earnings,
    load_earnings,
    reported_flags,
    reporting_soon,
    save_round,
    slots_done,
    stock_symbols,
)

logger = logging.getLogger(__name__)

RETRY_AFTER = timedelta(minutes=15)
# Watchlist-only symbols show in the pack only when they report within this many trading
# days (held and flagged symbols always do), to keep the pack small.
WATCHLIST_REPORT_DAYS = 10


async def load_earnings_cache(desk: Desk) -> None:
    """Load the cached earnings at start (errors logged: the next fetch fills it)."""
    state = desk.earnings
    if state is None:
        return
    db, today = desk.db, trading_day(desk.clock())
    try:
        state.data = await desk.offload(lambda: load_earnings(db, today))
    except Exception:  # noqa: BLE001 - earnings are optional; the desk runs without them
        logger.exception("couldn't load the cached earnings")


async def refresh_earnings(desk: Desk) -> None:
    """Fetch if a slot is due, then raise today's earnings_soon flags. Never raises."""
    state = desk.earnings
    if state is None or state.is_disabled:
        return
    try:
        await _fetch_if_due(desk, state)
        now = desk.clock()
        desk.watcher.raise_flags(state.flagger.soon(state.data, desk.held, trading_day(now), now))
    except Exception:  # noqa: BLE001 - a failed tick only means older earnings data
        logger.exception("earnings refresh failed")


def earnings_soon_symbols(desk: Desk) -> frozenset[str]:
    """Stocks reporting within the earnings window (empty when the feature is off)."""
    if desk.earnings is None:
        return frozenset()
    return reporting_soon(desk.earnings.data, trading_day(desk.clock()))


def pack_earnings(
    desk: Desk, focus: Iterable[str], watchlist: Iterable[str]
) -> tuple[EarningsLine, ...]:
    """The pack's earnings lines: focus symbols (held, flagged) whenever they have data,
    then watchlist symbols reporting within WATCHLIST_REPORT_DAYS trading days."""
    if desk.earnings is None:
        return ()
    data, today = desk.earnings.data, trading_day(desk.clock())
    focused = earnings_lines(data, stock_symbols(focus), today)
    shown = {line.symbol for line in focused}
    watched = [
        line
        for line in earnings_lines(data, stock_symbols(watchlist), today)
        if line.symbol not in shown
        and line.trading_days_until is not None
        and line.trading_days_until <= WATCHLIST_REPORT_DAYS
    ]
    return focused + tuple(watched)


async def _fetch_if_due(desk: Desk, state: EarningsState) -> None:
    """Run the due fetch slot, if any, unless waiting out a retry."""
    now = desk.clock()
    if state.retry_at is not None and now < state.retry_at:
        return
    db, today = desk.db, trading_day(now)
    done = await desk.offload(lambda: slots_done(db, today))
    due = due_slot(now.astimezone(MARKET_TZ).time(), done)
    if due is not None:
        await _fetch(desk, state, today, due)


async def _fetch(
    desk: Desk, state: EarningsState, today: date, due: tuple[str, frozenset[str]]
) -> None:
    """One fetch round: Finnhub on a thread, then store, reload and flag."""
    slot, covered = due
    symbols = stock_symbols(_fetch_symbols(desk))
    now = desk.clock()
    try:
        result = await asyncio.to_thread(
            fetch_earnings, state.client, symbols, today, slot == MORNING
        )
    except FinnhubAuthError as error:
        logger.error("fundamentals off until restart: %s", error)
        state.is_disabled = True
        return
    except (FinnhubRateLimited, FinnhubUnreachable) as error:
        _retry_later(state, now, str(error))
        return
    if symbols and not result.events:
        _retry_later(state, now, "every Finnhub call failed")
        return
    flags = reported_flags(state.data, result.events, desk.held, now)
    db = desk.db
    state.data = await desk.offload(lambda: save_round(db, result, today, covered))
    state.retry_at = None
    logger.info("earnings %s fetch: %d symbols, %d failed", slot, len(symbols), len(result.failed))
    desk.watcher.raise_flags(flags)


def _fetch_symbols(desk: Desk) -> list[str]:
    """What to fetch: the stock watchlist, held symbols, streamed stocks (agent adds
    included) and the research brief's ideas (stock_symbols drops crypto, maps options)."""
    ideas = [idea.symbol for idea in desk.brief.ideas] if desk.brief else []
    return [
        *desk.settings.stream.watchlist_stocks,
        *desk.held,
        *desk.watcher.stock_symbols(),
        *ideas,
    ]


def _retry_later(state: EarningsState, now: datetime, why: str) -> None:
    """Log and hold off fetching for RETRY_AFTER."""
    state.retry_at = now + RETRY_AFTER
    logger.warning("earnings fetch failed (%s); retrying after %s", why, state.retry_at)
