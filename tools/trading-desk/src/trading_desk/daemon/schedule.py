"""Schedule math for the daemon's timers (spec 7.5, 7.6): pure functions of the time.

The pre-market and end-of-day decision runs happen at `[cadence] premarket_time` and
`eod_time` (New York time) on trading days; triage batches every `triage_batch_seconds`
in regular hours and every `overnight_triage_seconds` otherwise (crypto never closes),
with each wait cut short at the open or close so the cadence switches on time.
"""

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from trading_desk.agents.context import TRIGGER_EOD, TRIGGER_PREMARKET
from trading_desk.books import MARKET_TZ
from trading_desk.config import Cadences

REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)
SATURDAY = 5
# A full week always holds a trading day, so the next run is found within this many days.
SEARCH_DAYS = 8


def is_trading_day(day: date) -> bool:
    """True on NYSE trading days.

    TODO: market holidays. The broker client has no Alpaca calendar/clock call yet
    (TradingApi has none); add GET /v2/calendar there and check it here. Until then a
    holiday runs the scheduled decisions anyway, and the broker's quote-age check and
    Alpaca's closed market keep anything from filling at a stale price.
    """
    return day.weekday() < SATURDAY


def is_regular_hours(now: datetime) -> bool:
    """True from 9:30 to 16:00 New York time on a trading day. now must be aware."""
    local = now.astimezone(MARKET_TZ)
    return is_trading_day(local.date()) and REGULAR_OPEN <= local.time() < REGULAR_CLOSE


def triage_seconds(now: datetime, cadences: Cadences) -> float:
    """How long to wait before the next triage batch: the cadence for now's session, cut
    at the next open or close (so the first batch after 9:30 isn't up to 30 min late)."""
    if is_regular_hours(now):
        cadence = cadences.triage_batch_seconds
    else:
        cadence = cadences.overnight_triage_seconds
    return min(cadence, (next_session_change(now) - now).total_seconds())


def next_session_change(now: datetime) -> datetime:
    """The next regular-hours open or close strictly after now (UTC). now must be aware."""
    return _next_at(now, [(REGULAR_OPEN, ""), (REGULAR_CLOSE, "")])[0]


def next_decision(now: datetime, cadences: Cadences) -> tuple[datetime, str]:
    """The next scheduled decision run strictly after now.

    Args:
        now: Timezone-aware current time.
        cadences: premarket_time and eod_time ("HH:MM", New York).

    Returns:
        (when, in UTC; TRIGGER_PREMARKET or TRIGGER_EOD). A run already past today is
        not made up: a daemon started at 10:00 ET waits for 16:15.
    """
    return _next_at(
        now,
        [
            (time.fromisoformat(cadences.premarket_time), TRIGGER_PREMARKET),
            (time.fromisoformat(cadences.eod_time), TRIGGER_EOD),
        ],
    )


def next_research(now: datetime, at: str) -> datetime:
    """The next research run strictly after now: `at` ("HH:MM", New York) on a trading day,
    in UTC. now must be aware."""
    return _next_at(now, [(time.fromisoformat(at), "")])[0]


def latest_research(after: datetime, now: datetime, at: str) -> datetime:
    """The last research run in (after, now]: after a sleep spanning days, today's slot
    (earlier ones are stale). At least one must fall in that window; both times aware."""
    due = next_research(after, at)
    while (later := next_research(due, at)) <= now:
        due = later
    return due


def latest_due(after: datetime, now: datetime, cadences: Cadences) -> tuple[datetime, str]:
    """The last scheduled decision run in (after, now]: after a sleep, the one worth
    catching up on (earlier ones are stale).

    Args:
        after: When the schedule was last looked at (timezone-aware).
        now: The current time; at least one run must fall in (after, now].
        cadences: premarket_time and eod_time.

    Returns:
        (when, in UTC; TRIGGER_PREMARKET or TRIGGER_EOD).
    """
    due = next_decision(after, cadences)
    # Bounded by the length of the sleep: two runs per trading day.
    while (later := next_decision(due[0], cadences))[0] <= now:
        due = later
    return due


def is_past_eod(now: datetime, cadences: Cadences) -> bool:
    """True from `eod_time` to midnight New York time on a trading day. now must be aware.

    The schedule timer sends the daily summaries when this holds after a run, so a PC that
    slept through both of today's runs still sends them, while an EOD run skipped from an
    earlier day (found the next morning) doesn't use up today's once-per-day summary.
    """
    local = now.astimezone(MARKET_TZ)
    eod = time.fromisoformat(cadences.eod_time)
    return is_trading_day(local.date()) and local.time() >= eod


def _next_at(now: datetime, times: Sequence[tuple[time, str]]) -> tuple[datetime, str]:
    """The first (New York time of day, label) strictly after now on a trading day, as
    (when in UTC, label)."""
    today = now.astimezone(MARKET_TZ).date()
    for offset in range(SEARCH_DAYS):
        day = today + timedelta(days=offset)
        if not is_trading_day(day):
            continue
        for at, label in sorted(times):
            when = datetime.combine(day, at, MARKET_TZ)
            if when > now:
                return when.astimezone(UTC), label
    raise AssertionError("no trading day within a week")  # unreachable: weekdays exist
