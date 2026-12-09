"""run_loops: the daemon's timers, as asyncio tasks until the stop event is set.

- feeds: the watcher's streams and news poll; a crash is logged and restarted with backoff
  (reset once a run has lasted longer than the longest backoff).
- triage: every [cadence] triage_batch_seconds in regular hours, overnight_triage_seconds
  otherwise, each wait cut at the open or close: the streamed symbols' day moves are
  checked (one snapshot fetch), then the flags triaged, only when the watcher has any.
- schedule: the pre-market and end-of-day decision runs on trading days; after the EOD
  run every book's daily summary is texted (summary.py), whatever its cycle did. A run
  found more than MAX_LATE past its time (the PC slept) is skipped with a log line and
  one text; after a sleep only the latest run already due counts (the first missed one
  is texted as skipped too), so a run still within MAX_LATE still runs. The daily
  summaries go after any run handled past today's EOD time (a skipped EOD run, or a
  skipped pre-market one when the PC slept through both).
- research: once per trading day at [research] time (before the pre-market run), the
  web research call whose ideas ride in that day's packs; only when [research] is on. A
  run found more than MAX_LATE late is skipped (logged); a failure never stops the desk.
- exits: every EXIT_CHECK_SECONDS, crossed code exits fire at the latest streamed price.
  A timer rather than a hook on each price update: placing an exit blocks on the broker,
  and a few seconds' delay is small next to a market order's own latency.
- maintenance: every MAINTENANCE_SECONDS, books are re-read (marks, halted flag, held
  symbols, code watches, exit follow-ups), each book's core rebalanced once per day on
  the first tick in regular hours (code only, no model), stale sources noted, usage-out
  actions re-run while the allowance is out, and desk.db is backed up once per New York day.

Every tick catches and logs its own errors, so one failure never stops the desk.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import date, datetime, timedelta

from trading_desk.books import trading_day
from trading_desk.config import BACKUPS_DIR, DB_PATH
from trading_desk.daemon.cycles import (
    CycleRequest,
    Desk,
    check_day_moves,
    check_exits,
    rebalance_cores,
    refresh_books,
    research_day,
    run_cycle_safely,
    run_usage_out_actions,
    triage_batch,
)
from trading_desk.daemon.schedule import (
    is_past_eod,
    is_regular_hours,
    latest_due,
    latest_research,
    next_decision,
    next_research,
    triage_seconds,
)
from trading_desk.daemon.summary import send_daily_summary
from trading_desk.store import backup_db
from trading_desk.watcher import MarketFeeds

logger = logging.getLogger(__name__)

EXIT_CHECK_SECONDS = 5
MAINTENANCE_SECONDS = 60
# Longest single sleep while waiting for a scheduled run, so a PC waking from sleep
# notices the time within a minute.
MAX_NAP_SECONDS = 60
# A scheduled run found later than this (the PC was asleep) is skipped, not fired late.
MAX_LATE = timedelta(minutes=30)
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
        asyncio.create_task(_schedule_loop(desk, stop), name="schedule"),
        asyncio.create_task(
            _every(stop, lambda: EXIT_CHECK_SECONDS, _exits_tick(desk)), name="exits"
        ),
        asyncio.create_task(
            _every(stop, lambda: MAINTENANCE_SECONDS, _upkeep_tick(desk, feeds)),
            name="maintenance",
        ),
    ]
    if desk.research is not None:
        tasks.append(asyncio.create_task(_research_loop(desk, stop), name="research"))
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


async def nap(stop: asyncio.Event, seconds: float) -> bool:
    """Sleep up to seconds; True as soon as stop is set."""
    try:
        await asyncio.wait_for(stop.wait(), timeout=max(seconds, 0))
    except TimeoutError:
        return False
    return True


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
    return lambda: triage_seconds(desk.clock(), desk.settings.cadences)


def _triage_tick(desk: Desk) -> Callable[[], Awaitable[None]]:
    """Check day moves, then drain the flags and triage them, if any."""

    async def tick() -> None:
        await check_day_moves(desk)
        flags = desk.watcher.drain()
        if flags:
            await triage_batch(desk, flags)

    return tick


async def _schedule_loop(desk: Desk, stop: asyncio.Event) -> None:
    """Run every book's pre-market and end-of-day decisions at their times. After a sleep
    only the latest run already due is handled (run if within MAX_LATE, else skipped); the
    first missed one, if earlier, gets a skip text too."""
    after = desk.clock()
    while True:
        first, first_trigger = next_decision(after, desk.settings.cadences)
        if await _nap_until(desk, stop, first):
            return
        now = desk.clock()  # one reading, so a run crossing midnight keeps its own ET day
        when, trigger = latest_due(after, now, desk.settings.cadences)
        if when != first:
            await _text_skipped(desk, first, first_trigger, now)
        await _handle_run(desk, when, trigger, now)
        after = now


async def _research_loop(desk: Desk, stop: asyncio.Event) -> None:
    """Run the pre-market research once per trading day at [research] time. A run found
    more than MAX_LATE late (the PC slept) is skipped: its ideas would be stale by then.
    After a sleep spanning days only the latest slot counts, like the schedule timer."""
    after = desk.clock()
    while True:
        at = desk.settings.research.time
        if await _nap_until(desk, stop, next_research(after, at)):
            return
        now = desk.clock()
        when = latest_research(after, now, at)  # after a long sleep, today's slot
        if now - when > MAX_LATE:
            logger.warning("skipped the research run due %s: %s late", when, now - when)
        else:
            await research_day(desk)
        after = now


async def _nap_until(desk: Desk, stop: asyncio.Event, when: datetime) -> bool:
    """Sleep until when in naps of at most MAX_NAP_SECONDS; True as soon as stop is set."""
    while (left := (when - desk.clock()).total_seconds()) > 0:
        if await nap(stop, min(left, MAX_NAP_SECONDS)):
            return True
    return False


async def _text_skipped(desk: Desk, when: datetime, trigger: str, now: datetime) -> None:
    """Log and text (once) a run the PC slept through."""
    logger.warning("skipped the %s run due %s: %s late", trigger, when, now - when)
    await desk.text_once(("skipped", trigger, when), f"skipped {trigger} run (PC asleep)")


async def _handle_run(desk: Desk, when: datetime, trigger: str, now: datetime) -> None:
    """Run (or skip, when found more than MAX_LATE late) one scheduled run for every book,
    then the daily summaries if they are due."""
    is_late = now - when > MAX_LATE
    if is_late:
        # The PC slept through it: a pre-market run at noon would act on a stale plan.
        await _text_skipped(desk, when, trigger, now)
    # Past today's EOD time rather than "this was the EOD run": a PC asleep through both
    # runs skips the pre-market one and the next run is tomorrow's, so today's summaries go
    # now (when is the latest run due, so no EOD run is still to come today).
    is_summary_due = is_past_eod(now, desk.settings.cadences)
    for book in desk.brokers:
        if not is_late:
            await run_cycle_safely(desk, book, CycleRequest(trigger))
        if is_summary_due:
            await _summary_safely(desk, book, now)


async def _summary_safely(desk: Desk, book: str, as_of: datetime) -> None:
    """send_daily_summary, with an error logged and kept on the book's status."""
    try:
        await send_daily_summary(desk, book, as_of)
    except Exception as error:  # noqa: BLE001 - one book's summary must not stop the rest
        logger.exception("daily summary for %s failed", book)
        desk.record_error(book, f"daily summary: {type(error).__name__}: {error}")


def _exits_tick(desk: Desk) -> Callable[[], Awaitable[None]]:
    """Fire crossed code exits."""
    return lambda: check_exits(desk)


def _upkeep_tick(desk: Desk, feeds: MarketFeeds) -> Callable[[], Awaitable[None]]:
    """Re-read books, note stale sources, re-run usage-out, back up once a day."""
    last_backup: list[date] = []

    async def tick() -> None:
        desk.state.stale_sources = feeds.stale_sources()
        await refresh_books(desk)
        if is_regular_hours(desk.clock()):
            await rebalance_cores(desk)
        if desk.state.is_usage_out:
            await run_usage_out_actions(desk)
        day = trading_day(desk.clock())
        if day not in last_backup:
            path = await desk.offload(lambda: backup_db(DB_PATH, BACKUPS_DIR, day))
            logger.info("desk.db backed up to %s", path)
            last_backup[:] = [day]

    return tick
