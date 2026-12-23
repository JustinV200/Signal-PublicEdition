"""run_loops: the daemon's timers, as asyncio tasks until the stop event is set.

- feeds: the watcher's streams and news poll; a crash is logged and restarted with backoff
  (reset once a run has lasted longer than the longest backoff).
- triage: every [cadence] triage_batch_seconds in regular hours, overnight_triage_seconds
  otherwise, each wait cut at the open or close: the streamed symbols' day moves are
  checked (one snapshot fetch), then the flags triaged, only when the watcher has any.
- schedule (scheduled/): the pre-market and end-of-day decision runs on trading days
  (holidays skipped, the EOD run moved with an early close, from the Alpaca calendar);
  after the EOD run every book's daily summary is texted (summary.py), whatever its cycle
  did. A pre-market run, or any run after the PC slept, found more than MAX_LATE past its
  time is skipped with a log line and one text ("PC asleep" only if it did); a late EOD
  run with no sleep (the calendar moved its slot) still runs. After a sleep only the
  latest run already due counts (the first missed one is texted as skipped too), so a
  run still within MAX_LATE still runs. See scheduled/README.md. The daily
  summaries go after any run handled past today's EOD time (a skipped EOD run, or a
  skipped pre-market one when the PC slept through both).
- research (scheduled/): once per trading day at [research] time (before the pre-market
  run), the web research call whose ideas ride in that day's packs; only when [research] is on. A
  run found more than MAX_LATE late is skipped (logged); a failure never stops the desk.
- earnings: every EARNINGS_CHECK_SECONDS on trading days, only when [fundamentals] is on
  with a key: a due Finnhub fetch slot (pre-market, after the open, after the close) and
  the earnings flags (cycles/earnings.py). Its own timer: a fetch takes a while (paced calls).
- exits: every EXIT_CHECK_SECONDS, crossed code exits fire at the latest streamed price.
  A timer rather than a hook on each price update: placing an exit blocks on the broker,
  and a few seconds' delay is small next to a market order's own latency.
- maintenance: every MAINTENANCE_SECONDS, books are re-read (marks, halted flag, held
  symbols, code watches, exit follow-ups), each book's core rebalanced once per day on
  the first tick in regular hours (code only, no model), stale sources noted, usage-out
  actions re-run while the allowance is out, the pass digest texted when due, and desk.db
  is backed up once per New York day.

Every tick catches and logs its own errors, so one failure never stops the desk.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import date

from trading_desk.books import trading_day
from trading_desk.config import BACKUPS_DIR, DB_PATH
from trading_desk.daemon.cycles import (
    Desk,
    check_day_moves,
    check_exits,
    rebalance_cores,
    refresh_books,
    refresh_earnings,
    run_usage_out_actions,
    send_digest,
    triage_batch,
)
from trading_desk.daemon.market_calendar import refresh_calendar, session_on
from trading_desk.daemon.schedule import is_regular_hours, triage_seconds
from trading_desk.daemon.scheduled import nap, research_loop, schedule_loop
from trading_desk.store import backup_db
from trading_desk.watcher import MarketFeeds

logger = logging.getLogger(__name__)

EXIT_CHECK_SECONDS = 5
EARNINGS_CHECK_SECONDS = 60
MAINTENANCE_SECONDS = 60
FEEDS_RESTART_MIN_SECONDS = 5
FEEDS_RESTART_MAX_SECONDS = 300


async def run_loops(desk: Desk, feeds: MarketFeeds, stop: asyncio.Event) -> None:
    """Run every timer until stop is set, then cancel them all.

    The timers are cancelled and awaited even when this task is cancelled itself (Ctrl+C),
    so none is still using desk.db when run_daemon closes it.
    """
    tasks = [
        asyncio.create_task(_feeds_loop(desk, feeds), name="feeds"),
        asyncio.create_task(_every(stop, _triage_wait(desk), _triage_tick(desk)), name="triage"),
        asyncio.create_task(schedule_loop(desk, stop), name="schedule"),
        asyncio.create_task(
            _every(stop, lambda: EXIT_CHECK_SECONDS, _exits_tick(desk)), name="exits"
        ),
        asyncio.create_task(
            _every(stop, lambda: MAINTENANCE_SECONDS, _upkeep_tick(desk, feeds)),
            name="maintenance",
        ),
    ]
    if desk.research is not None:
        tasks.append(asyncio.create_task(research_loop(desk, stop), name="research"))
    if desk.earnings is not None:
        tick = _every(stop, lambda: EARNINGS_CHECK_SECONDS, _earnings_tick(desk))
        tasks.append(asyncio.create_task(tick, name="earnings"))
    for task in tasks:
        task.add_done_callback(_log_timer_crash)
    try:
        await stop.wait()
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _log_timer_crash(task: asyncio.Task) -> None:
    """Log a timer that ended with an error (a dead timer must not be silent)."""
    if not task.cancelled() and task.exception() is not None:
        logger.error("timer %s stopped", task.get_name(), exc_info=task.exception())


async def _every(
    stop: asyncio.Event, wait: Callable[[], float], tick: Callable[[], Awaitable[None]]
) -> None:
    """Run tick after each wait() seconds until stop; a failed tick is logged, not fatal."""
    while not await nap(stop, wait()):
        try:
            await tick()
        except Exception:  # noqa: BLE001 - a timer must outlive any one failure
            logger.exception("timer tick failed")


async def _feeds_loop(desk: Desk, feeds: MarketFeeds) -> None:
    """Run the market feeds forever, restarting after a crash with doubling backoff. A run
    that lasted longer than the longest backoff was healthy, so the backoff starts over."""
    delay = FEEDS_RESTART_MIN_SECONDS
    while True:
        started = time.monotonic()
        try:
            await feeds.run(desk.watcher)
        except* Exception as group:
            if time.monotonic() - started > FEEDS_RESTART_MAX_SECONDS:
                delay = FEEDS_RESTART_MIN_SECONDS
            logger.error("market feeds crashed; restarting in %ss", delay, exc_info=group)
        await asyncio.sleep(delay)
        delay = min(delay * 2, FEEDS_RESTART_MAX_SECONDS)


def _triage_wait(desk: Desk) -> Callable[[], float]:
    """Seconds to the next triage batch (market hours or overnight)."""
    return lambda: triage_seconds(desk.clock(), desk.settings.cadences, desk.calendar)


def _triage_tick(desk: Desk) -> Callable[[], Awaitable[None]]:
    """Check day moves, then drain the flags and triage them, if any."""

    async def tick() -> None:
        await check_day_moves(desk)
        flags = desk.watcher.drain()
        if flags:
            await triage_batch(desk, flags)

    return tick


def _earnings_tick(desk: Desk) -> Callable[[], Awaitable[None]]:
    """Fetch earnings when a slot is due and raise earnings flags, on trading days only
    (holidays skipped through the market calendar)."""

    async def tick() -> None:
        if session_on(trading_day(desk.clock()), desk.calendar) is not None:
            await refresh_earnings(desk)

    return tick


def _exits_tick(desk: Desk) -> Callable[[], Awaitable[None]]:
    """Fire crossed code exits."""
    return lambda: check_exits(desk)


def _upkeep_tick(desk: Desk, feeds: MarketFeeds) -> Callable[[], Awaitable[None]]:
    """Re-read books, note stale sources, re-run usage-out, send a due digest, back up once
    a day."""
    last_backup: list[date] = []

    async def tick() -> None:
        desk.state.stale_sources = feeds.stale_sources()
        await refresh_books(desk)
        await refresh_calendar(desk)
        if is_regular_hours(desk.clock(), desk.calendar):
            await rebalance_cores(desk)
        if desk.state.is_usage_out:
            await run_usage_out_actions(desk)
        await send_digest(desk)
        day = trading_day(desk.clock())
        if day not in last_backup:
            path = await desk.offload(lambda: backup_db(DB_PATH, BACKUPS_DIR, day))
            logger.info("desk.db backed up to %s", path)
            last_backup[:] = [day]

    return tick
