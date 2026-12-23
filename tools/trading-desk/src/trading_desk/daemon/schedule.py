"""Schedule math for the daemon's timers (spec 7.5, 7.6): pure functions of the time.

The pre-market and end-of-day decision runs happen at `[cadence] premarket_time` and
`eod_time` (New York time) on trading days; triage batches every `triage_batch_seconds`
in regular hours and every `overnight_triage_seconds` otherwise (crypto never closes),
with each wait cut short at the open or close so the cadence switches on time.

Holidays and early closes come from the Alpaca calendar (market_calendar.py), passed as the
`calendar` argument; without one (None, or a day it doesn't cover) only weekends are skipped.
On an early close the EOD run moves with the close (same gap after it as after 16:00).
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime, time, timedelta

from trading_desk.agents.context import TRIGGER_EOD, TRIGGER_PREMARKET
from trading_desk.books import MARKET_TZ
from trading_desk.config import Cadences
from trading_desk.daemon.market_calendar import (
    MarketCalendar,
    Session,
    eod_at,
    session_on,
)

# A holiday stretch (long weekend plus an adjacent holiday) is at most 4 closed days, so the
# next run is found within this many days.
SEARCH_DAYS = 10
# One timer slot: its label and its New York time of day, given the day's (open, close).
type Slot = tuple[str, Callable[[Session], time]]


def is_regular_hours(now: datetime, calendar: MarketCalendar | None = None) -> bool:
    """True from the open to the close (16:00, earlier on an early close) New York time on
    a trading day. now must be aware."""
    local = now.astimezone(MARKET_TZ)
    session = session_on(local.date(), calendar)
    return session is not None and session[0] <= local.time() < session[1]


def triage_seconds(
    now: datetime, cadences: Cadences, calendar: MarketCalendar | None = None
) -> float:
    """How long to wait before the next triage batch: the cadence for now's session, cut
    at the next open or close (so the first batch after 9:30 isn't up to 30 min late)."""
    if is_regular_hours(now, calendar):
        cadence = cadences.triage_batch_seconds
    else:
        cadence = cadences.overnight_triage_seconds
    return min(cadence, (next_session_change(now, calendar) - now).total_seconds())


def next_session_change(now: datetime, calendar: MarketCalendar | None = None) -> datetime:
    """The next regular-hours open or close strictly after now (UTC). now must be aware."""
    return _next_at(now, [("", _open), ("", _close)], calendar)[0]


def next_decision(
    now: datetime, cadences: Cadences, calendar: MarketCalendar | None = None
) -> tuple[datetime, str]:
    """The next scheduled decision run strictly after now.

    Args:
        now: Timezone-aware current time.
        cadences: premarket_time and eod_time ("HH:MM", New York).

    Returns:
        (when, in UTC; TRIGGER_PREMARKET or TRIGGER_EOD). A run already past today is
        not made up: a daemon started at 10:00 ET waits for 16:15.
    """
    return _next_at(now, _decision_slots(cadences), calendar)


def next_research(now: datetime, at: str, calendar: MarketCalendar | None = None) -> datetime:
    """The next research run strictly after now: `at` ("HH:MM", New York) on a trading day,
    in UTC. now must be aware."""
    return _next_at(now, [("", _fixed(time.fromisoformat(at)))], calendar)[0]


def latest_research(
    after: datetime, now: datetime, at: str, calendar: MarketCalendar | None = None
) -> datetime:
    """The last research run in (after, now]: after a sleep spanning days, today's slot
    (earlier ones are stale). At least one must fall in that window; both times aware."""
    due = next_research(after, at, calendar)
    while (later := next_research(due, at, calendar)) <= now:
        due = later
    return due


def is_past_eod(now: datetime, cadences: Cadences, calendar: MarketCalendar | None = None) -> bool:
    """True from the EOD run time (`eod_time`; earlier on an early close) to midnight New
    York time on a trading day. now must be aware.

    The schedule timer sends the daily summaries when this holds after a run, so a PC that
    slept through both of today's runs still sends them, while an EOD run skipped from an
    earlier day (found the next morning) doesn't use up today's once-per-day summary.
    """
    local = now.astimezone(MARKET_TZ)
    session = session_on(local.date(), calendar)
    return session is not None and local.time() >= _eod_slot(cadences)(session)


def _open(session: Session) -> time:
    return session[0]


def _close(session: Session) -> time:
    return session[1]


def _fixed(at: time) -> Callable[[Session], time]:
    """A slot at the same New York time every trading day."""
    return lambda _session: at


def _eod_slot(cadences: Cadences) -> Callable[[Session], time]:
    """The EOD run time: eod_time on a regular day, moved with the close on an early one."""
    return lambda session: eod_at(session[1], time.fromisoformat(cadences.eod_time))


def _decision_slots(cadences: Cadences) -> list[Slot]:
    """The pre-market and EOD run slots."""
    return [
        (TRIGGER_PREMARKET, _fixed(time.fromisoformat(cadences.premarket_time))),
        (TRIGGER_EOD, _eod_slot(cadences)),
    ]


def _next_at(
    now: datetime, slots: Sequence[Slot], calendar: MarketCalendar | None
) -> tuple[datetime, str]:
    """The first (label, New York time of day) slot strictly after now on a trading day, as
    (when in UTC, label). Each day's slots are tried in time order."""
    today = now.astimezone(MARKET_TZ).date()
    for offset in range(SEARCH_DAYS):
        day = today + timedelta(days=offset)
        session = session_on(day, calendar)
        if session is None:
            continue
        timed = sorted((at(session), label) for label, at in slots)
        for at, label in timed:
            when = datetime.combine(day, at, MARKET_TZ)
            if when > now:
                return when.astimezone(UTC), label
    # Only odd calendar data gets here; weekdays-only always has a day, so a timer never dies.
    return _next_at(now, slots, None)
