"""The schedule timer (pre-market and EOD decision runs) and the research timer.

Both wait in naps (naps.py) for their next slot under the current market calendar, then
hand the due run to runs.py. Started by loops.run_loops.

The owner's overrides (`.state/timers.json`, written by `trading-desk schedules`, see
trading_desk.timers) are re-read at every nap and every slot: a moved time takes effect
within a minute, and a paused timer's slot is skipped with a log line. A slot of a timer
that is before the time `set` moved it (`set_at`) is dropped with a warning, so a time moved
to earlier than now doesn't fire at once; other timers' slots are untouched, and a `set_at`
in the future (a skewed clock) is ignored.
"""

import asyncio
import logging
from collections.abc import Iterator
from datetime import datetime
from functools import partial

from trading_desk.config import STATE_DIR, Cadences
from trading_desk.daemon.cycles import Desk, research_day
from trading_desk.daemon.market_calendar import MarketCalendar, refresh_calendar
from trading_desk.daemon.schedule import latest_research, next_decision, next_research
from trading_desk.daemon.scheduled.naps import nap_until
from trading_desk.daemon.scheduled.runs import MAX_LATE, handle_run, text_skipped
from trading_desk.timers import (
    Overrides,
    TimerOverride,
    TimersFileError,
    effective_cadences,
    effective_research_time,
    load_overrides,
)

logger = logging.getLogger(__name__)

# Where `.state/timers.json` lives (tests point it at a temp folder). Desk has no state dir.
TIMERS_DIR = STATE_DIR
# The last unreadable-file message logged, so the timers' every-nap re-read warns once.
_last_warning = ""


async def schedule_loop(desk: Desk, stop: asyncio.Event) -> None:
    """Run every book's pre-market and end-of-day decisions at their times. After a sleep
    only the latest run already due is handled (run if within MAX_LATE, else skipped); the
    first missed one, if earlier, gets a skip text too. A paused timer's run is skipped
    with a log line instead (its EOD summaries still go)."""
    after = desk.clock()
    while True:
        await refresh_calendar(desk)
        since = desk.clock()  # after the refresh: a slow fetch is not a sleep
        stopped, slept = await nap_until(desk, stop, partial(_next_run, desk, after), since)
        if stopped:
            return
        now = desk.clock()  # one reading, so a run crossing midnight keeps its own ET day
        overrides = _overrides()
        cadences = effective_cadences(desk.settings.cadences, overrides)
        due: list[tuple[datetime, str]] = []
        for when, trigger, is_stale in _slots(after, cadences, overrides, desk.calendar, now):
            if when > now:
                break
            if is_stale:
                logger.warning(
                    "dropped the %s run due %s: its time was just changed", trigger, when
                )
            else:
                due.append((when, trigger))
        if not due:
            continue  # guard: the clock stepped back since the nap's last reading
        first, first_trigger = due[0]
        when, trigger = due[-1]  # after a sleep only the latest counts
        if slept and when != first and not overrides.get(first_trigger).is_paused:
            await text_skipped(desk, first, first_trigger, now, slept)
        elif when != first:
            reason = "paused" if slept else "the calendar moved the slots"
            logger.warning("dropped the %s run due %s: %s", first_trigger, first, reason)
        is_paused = overrides.get(trigger).is_paused  # a trigger is its timer's id
        await handle_run(desk, when, trigger, now, slept, cadences=cadences, is_paused=is_paused)
        after = now


async def research_loop(desk: Desk, stop: asyncio.Event) -> None:
    """Run the pre-market research once per trading day at [research] time (or the owner's
    override). A run found more than MAX_LATE late (the PC slept) is skipped: its ideas
    would be stale by then. A paused timer's slot is skipped too. After a sleep spanning
    days only the latest slot counts, like the schedule timer."""
    after = desk.clock()
    while True:
        await refresh_calendar(desk)
        since = desk.clock()  # after the refresh and any run: neither is a sleep
        slot = partial(_next_research, desk, after)
        if (await nap_until(desk, stop, slot, since))[0]:
            return
        now = desk.clock()
        if slot() > now:
            continue  # guard: the clock stepped back since the nap's last reading
        overrides = _overrides()
        at = effective_research_time(desk.settings.research, overrides)
        # After a long sleep, today's slot.
        when = latest_research(after, now, at, desk.calendar)
        if _is_stale(when, overrides.get("research"), now):
            logger.warning("dropped the research run due %s: its time was just changed", when)
        elif overrides.get("research").is_paused:
            logger.info("skipped the research run due %s: paused", when)
        elif now - when > MAX_LATE:
            logger.warning("skipped the research run due %s: %s late", when, now - when)
        else:
            await research_day(desk)
        after = now


def _next_research(desk: Desk, after: datetime) -> datetime:
    """When the next research run is, under the calendar and overrides as they are now."""
    overrides = _overrides()
    research, now = overrides.get("research"), desk.clock()
    at = effective_research_time(desk.settings.research, overrides)
    while _is_stale(slot := next_research(after, at, desk.calendar), research, now):
        after = slot
    return slot


def _next_run(desk: Desk, after: datetime) -> datetime:
    """When the next scheduled decision run is, under the calendar and overrides as now."""
    overrides = _overrides()
    cadences = effective_cadences(desk.settings.cadences, overrides)
    slots = _slots(after, cadences, overrides, desk.calendar, desk.clock())
    return next(when for when, _trigger, is_stale in slots if not is_stale)


def _slots(
    after: datetime,
    cadences: Cadences,
    overrides: Overrides,
    calendar: MarketCalendar | None,
    now: datetime,
) -> Iterator[tuple[datetime, str, bool]]:
    """Every decision slot after `after`, in order, as (when, trigger, is_stale)."""
    while True:
        when, trigger = next_decision(after, cadences, calendar)
        yield when, trigger, _is_stale(when, overrides.get(trigger), now)
        after = when


def _is_stale(when: datetime, timer: TimerOverride, now: datetime) -> bool:
    """Whether a slot is before the time `set` moved its timer, so it doesn't count (a
    time moved to earlier than now would otherwise fire at once). A set_at after `now`
    (a skewed clock) is ignored, or it would freeze the timer."""
    return timer.set_at is not None and timer.set_at <= now and when < timer.set_at


def _overrides() -> Overrides:
    """The timers file's overrides; a file that can't be read is logged (again only when
    the problem changes or comes back after a good read) and the config's times are used."""
    global _last_warning
    try:
        overrides = load_overrides(TIMERS_DIR)
    except TimersFileError as error:
        if str(error) != _last_warning:
            logger.warning("%s; using config.toml's times", error)
        _last_warning = str(error)
        return Overrides()
    _last_warning = ""
    return overrides
