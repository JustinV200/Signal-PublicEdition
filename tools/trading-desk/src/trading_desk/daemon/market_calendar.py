"""MarketCalendar: NYSE holidays and early closes from Alpaca's GET /v2/calendar.

The daemon's schedule math (schedule.py) asks it which days trade and when the session opens
and closes. It covers a window of days; a day outside the window (or no calendar at all, as
when the fetch failed) falls back to "weekdays, 9:30 to 16:00", the desk's old behaviour.
refresh_calendar keeps it fresh on the Desk; a failed fetch is logged and retried later.
"""

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from typing import TYPE_CHECKING, Any

from trading_desk.books import IDLE_LOOKBACK_DAYS, MARKET_TZ

if TYPE_CHECKING:
    from trading_desk.daemon.cycles import Desk

logger = logging.getLogger(__name__)

REGULAR_OPEN = time(9, 30)
REGULAR_CLOSE = time(16, 0)
SATURDAY = 5
# How far ahead to fetch, and when to fetch again (a day's rows don't change; the window
# just has to stay ahead of the schedule's look-ahead).
WINDOW_DAYS = 45
# How far back to fetch: past sessions let the premarket idle-cash count (books.idle_days)
# skip past holidays; a week past its look-back for margin.
PAST_DAYS = IDLE_LOOKBACK_DAYS + 7
REFRESH_BELOW_DAYS = 14
# After a failed fetch, wait this long before the next try.
RETRY_AFTER = timedelta(minutes=10)
# An answer ending more than this many days before the requested end is cut short.
MAX_SHORTFALL = timedelta(days=7)
# The longest real closed stretch is 4 days (Friday holiday, weekend, Monday holiday), so
# sessions further apart than this mean rows are missing.
MAX_GAP = timedelta(days=5)
# A fixed base date for time-of-day arithmetic (date.min would overflow going backwards).
_BASE_DAY = date(2000, 1, 1)

type Session = tuple[time, time]


@dataclass(frozen=True)
class MarketCalendar:
    """Trading sessions for the days start..end.

    Attributes:
        start: First day covered.
        end: Last day covered.
        sessions: Trading day -> (open, close) in New York time; absent days are closed.
    """

    start: date
    end: date
    sessions: dict[date, Session]

    def session(self, day: date) -> Session | None:
        """(open, close) on day, or None when the market is closed. A day outside the
        window gets the weekday rule."""
        if self.start <= day <= self.end:
            return self.sessions.get(day)
        return default_session(day)


def default_session(day: date) -> Session | None:
    """The weekday-only fallback: regular hours Monday to Friday."""
    return (REGULAR_OPEN, REGULAR_CLOSE) if day.weekday() < SATURDAY else None


def session_on(day: date, calendar: MarketCalendar | None) -> Session | None:
    """(open, close) on day from the calendar, or the weekday fallback without one."""
    return default_session(day) if calendar is None else calendar.session(day)


def parse_calendar(rows: list[dict[str, Any]], start: date, end: date) -> MarketCalendar:
    """Build a MarketCalendar from GET /v2/calendar rows.

    The window ends at the last session returned, so days past it use the weekday rule.

    Raises:
        ValueError: No rows, a row without a usable date/open/close, or an answer that stops
            more than MAX_SHORTFALL before `end`, or a gap over MAX_GAP between sessions
            (a window of weeks always holds trading days, so an empty or holey answer is an
            error, not "all holidays").
    """
    if not rows:
        raise ValueError("Alpaca calendar came back empty")
    try:
        sessions = {
            date.fromisoformat(row["date"]): (
                time.fromisoformat(row["open"]),
                time.fromisoformat(row["close"]),
            )
            for row in rows
        }
        if any(opens >= closes for opens, closes in sessions.values()):
            raise ValueError("a session opens at or after it closes")
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"unreadable Alpaca calendar row ({type(error).__name__})") from error
    days = sorted(sessions)
    last = days[-1]
    if last < end - MAX_SHORTFALL:
        raise ValueError(f"Alpaca calendar stops early at {last}")
    if any(later - earlier > MAX_GAP for earlier, later in zip([start, *days], days, strict=False)):
        raise ValueError("Alpaca calendar has a gap between sessions")
    return MarketCalendar(start, last, sessions)


def needs_refresh(calendar: MarketCalendar | None, today: date) -> bool:
    """True when there is no calendar or it covers fewer than REFRESH_BELOW_DAYS ahead."""
    return calendar is None or calendar.end < today + timedelta(days=REFRESH_BELOW_DAYS)


async def refresh_calendar(desk: "Desk") -> None:
    """Fetch the calendar into desk.calendar when it is missing or running short.

    Never raises: on failure the old calendar stays (none means weekdays only), the error
    is logged, and the next try waits RETRY_AFTER (desk.calendar_retry_at, which is also
    set during the fetch so the three timers don't each send one at startup).
    """
    now = desk.clock()
    today = now.astimezone(MARKET_TZ).date()
    if not needs_refresh(desk.calendar, today):
        return
    if desk.calendar_retry_at is not None and now < desk.calendar_retry_at:
        return
    desk.calendar_retry_at = now + RETRY_AFTER
    start, end = today - timedelta(days=PAST_DAYS), today + timedelta(days=WINDOW_DAYS)
    # The calendar is market-wide: any book's account will do, so a failing one is skipped.
    for broker in desk.brokers.values():
        try:
            rows = await desk.offload(
                lambda b=broker: b.call(
                    lambda: b.api.get_calendar(start.isoformat(), end.isoformat())
                )
            )
            desk.calendar = parse_calendar(rows, start, end)
            break
        except Exception as error:  # noqa: BLE001 - a bad calendar must never stop a timer
            logger.warning("market calendar fetch failed (%s)", error)
    else:
        # A slow failed fetch shouldn't eat the wait: count RETRY_AFTER from now.
        desk.calendar_retry_at = desk.clock() + RETRY_AFTER
        logger.warning("no book could fetch the market calendar; using weekdays-only")
        return
    desk.calendar_retry_at = None
    logger.info("market calendar loaded: %d sessions to %s", len(desk.calendar.sessions), end)


def eod_at(close: time, eod_time: time) -> time:
    """The EOD decision time on a day closing at `close`: the same gap after the close as
    eod_time is after the regular 16:00 (16:15 -> 13:15 on a 13:00 early close)."""
    gap = datetime.combine(_BASE_DAY, eod_time) - datetime.combine(_BASE_DAY, REGULAR_CLOSE)
    return (datetime.combine(_BASE_DAY, close) + gap).time()
