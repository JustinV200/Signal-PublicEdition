"""Handling one due scheduled run: run it for every book or skip it, then the summaries.

Called by the schedule timer (timers.py), which passes the effective cadences (config.toml's
times with the owner's overrides) so the summary's "past EOD" matches a moved EOD time.
"""

import logging
from datetime import datetime, timedelta

from trading_desk.agents.context import TRIGGER_PREMARKET
from trading_desk.config import Cadences
from trading_desk.daemon.cycles import CycleRequest, Desk, run_cycle_safely
from trading_desk.daemon.schedule import is_past_eod
from trading_desk.daemon.summary import send_daily_summary

logger = logging.getLogger(__name__)

# A pre-market run, or any run after the PC slept, found later than this is skipped.
MAX_LATE = timedelta(minutes=30)


async def text_skipped(
    desk: Desk, when: datetime, trigger: str, now: datetime, slept: bool
) -> None:
    """Log and text (once) a run that was skipped for being late. The text says the PC
    slept only when it did."""
    logger.warning("skipped the %s run due %s: %s late", trigger, when, now - when)
    why = "PC asleep" if slept else "late"
    await desk.text_once(("skipped", trigger, when), f"skipped {trigger} run ({why})")


async def handle_run(
    desk: Desk,
    when: datetime,
    trigger: str,
    now: datetime,
    slept: bool,
    *,
    cadences: Cadences,
    is_paused: bool,
) -> None:
    """Run (or skip) one scheduled run for every book, then the daily summaries if due.

    A run more than MAX_LATE late is skipped when the PC slept or it is the pre-market run
    (a stale plan at noon). A late EOD run with no sleep (the calendar loaded late and moved
    the slot earlier, an early close) still runs: the after-close decision is as useful at
    14:00 as at 13:15.

    Args:
        cadences: The times in force (config.toml's with the owner's overrides applied).
        is_paused: The owner paused this timer: no cycles and no skipped text (a log line
            only), but the summaries still go when due (they aren't decisions).
    """
    is_late = now - when > MAX_LATE
    is_skipped = is_paused or (is_late and (slept or trigger == TRIGGER_PREMARKET))
    if is_late and not is_skipped:
        logger.warning("the %s run due %s is %s late; running anyway", trigger, when, now - when)
    if is_paused:
        logger.info("skipped the %s run due %s: paused", trigger, when)
    elif is_skipped:
        await text_skipped(desk, when, trigger, now, slept)
    # Past today's EOD time rather than "this was the EOD run": a PC asleep through both
    # runs skips the pre-market one and the next run is tomorrow's, so today's summaries go
    # now (when is the latest run due, so no EOD run is still to come today).
    is_summary_due = is_past_eod(now, cadences, desk.calendar)
    for book in desk.brokers:
        if not is_skipped:
            await run_cycle_safely(desk, book, CycleRequest(trigger))
        if is_summary_due:
            await summary_safely(desk, book, now)


async def summary_safely(desk: Desk, book: str, as_of: datetime) -> None:
    """send_daily_summary, with an error logged and kept on the book's status."""
    try:
        await send_daily_summary(desk, book, as_of)
    except Exception as error:  # noqa: BLE001 - one book's summary must not stop the rest
        logger.exception("daily summary for %s failed", book)
        desk.record_error(book, f"daily summary: {type(error).__name__}: {error}")
